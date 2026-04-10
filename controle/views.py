import calendar
from datetime import date
from decimal import Decimal

from django.contrib import messages
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Sum
from django.db.models.functions import ExtractDay
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import CartaoCreditoForm, CategoriaForm, ConfiguracaoSistemaForm, LancamentoForm, RecorrenciaForm
from .models import (
    CartaoCredito,
    Categoria,
    ConfiguracaoSistema,
    FormaPagamento,
    Lancamento,
    ParcelaLancamento,
    RecorrenciaMensal,
    add_months,
)

MESES_ANO = [
    (1, "Janeiro"),
    (2, "Fevereiro"),
    (3, "Março"),
    (4, "Abril"),
    (5, "Maio"),
    (6, "Junho"),
    (7, "Julho"),
    (8, "Agosto"),
    (9, "Setembro"),
    (10, "Outubro"),
    (11, "Novembro"),
    (12, "Dezembro"),
]



def maybe_login_required(view_func):
    if getattr(settings, "PUBLIC_DEMO", False):
        return view_func
    return login_required(view_func)

def garantir_formas_padrao() -> None:
    defaults = [
        (FormaPagamento.Codigo.PIX, "PIX"),
        (FormaPagamento.Codigo.DINHEIRO, "Dinheiro"),
        (FormaPagamento.Codigo.DEBITO, "Débito"),
        (FormaPagamento.Codigo.CREDITO, "Crédito"),
        (FormaPagamento.Codigo.BOLETO, "Boleto"),
        (FormaPagamento.Codigo.TRANSFERENCIA, "Transferência"),
        (FormaPagamento.Codigo.OUTRO, "Outro"),
    ]
    for codigo, nome in defaults:
        FormaPagamento.objects.update_or_create(codigo=codigo, defaults={"nome": nome})


def _periodo_selecionado(request: HttpRequest) -> tuple[int, int, date, date]:
    hoje = date.today()
    mes = request.GET.get("mes", hoje.month)
    ano = request.GET.get("ano", hoje.year)

    try:
        mes = int(mes)
    except (TypeError, ValueError):
        mes = hoje.month

    try:
        ano = int(ano)
    except (TypeError, ValueError):
        ano = hoje.year

    mes = min(max(1, mes), 12)
    ano = min(max(2000, ano), hoje.year + 2)

    ultimo_dia = calendar.monthrange(ano, mes)[1]
    inicio = date(ano, mes, 1)
    fim = date(ano, mes, ultimo_dia)
    return mes, ano, inicio, fim


def _primeiro_dia_mes(data_ref: date) -> date:
    return date(data_ref.year, data_ref.month, 1)


def _iter_meses(inicio: date, fim: date):
    atual = _primeiro_dia_mes(inicio)
    limite = _primeiro_dia_mes(fim)
    while atual <= limite:
        yield atual
        atual = add_months(atual, 1)


def gerar_lancamentos_recorrentes(data_limite: date) -> None:
    limite_mes = _primeiro_dia_mes(data_limite)
    regras = RecorrenciaMensal.objects.filter(ativo=True, data_inicio__lte=data_limite).select_related(
        "categoria",
        "forma_pagamento",
        "cartao",
    )

    for regra in regras:
        mes_inicial = _primeiro_dia_mes(regra.data_inicio)
        mes_final_regra = _primeiro_dia_mes(regra.data_fim) if regra.data_fim else limite_mes
        mes_final = min(mes_final_regra, limite_mes)
        if mes_inicial > mes_final:
            continue

        if regra.ultimo_mes_gerado:
            inicio_geracao = max(mes_inicial, add_months(_primeiro_dia_mes(regra.ultimo_mes_gerado), 1))
        else:
            inicio_geracao = mes_inicial

        if inicio_geracao > mes_final:
            continue

        meses_existentes = set(
            Lancamento.objects.filter(
                recorrencia=regra,
                referencia_mes__range=(inicio_geracao, mes_final),
            ).values_list("referencia_mes", flat=True)
        )

        ultimo_gerado = regra.ultimo_mes_gerado
        for mes_ref in _iter_meses(inicio_geracao, mes_final):
            if mes_ref in meses_existentes:
                ultimo_gerado = mes_ref
                continue

            ultimo_dia_mes = calendar.monthrange(mes_ref.year, mes_ref.month)[1]
            dia_lancamento = min(regra.dia_vencimento, ultimo_dia_mes)

            lancamento = Lancamento.objects.create(
                descricao=regra.descricao,
                categoria=regra.categoria,
                tipo=regra.tipo,
                pessoa=regra.pessoa,
                forma_pagamento=regra.forma_pagamento,
                cartao=regra.cartao,
                quantidade_parcelas=regra.quantidade_parcelas,
                valor=regra.valor,
                data=date(mes_ref.year, mes_ref.month, dia_lancamento),
                observacao=regra.observacao,
                confirmado=False,
                recorrencia=regra,
                referencia_mes=mes_ref,
            )
            lancamento.gerar_parcelas()
            ultimo_gerado = mes_ref

        if ultimo_gerado and ultimo_gerado != regra.ultimo_mes_gerado:
            regra.ultimo_mes_gerado = ultimo_gerado
            regra.save(update_fields=["ultimo_mes_gerado", "atualizado_em"])


def _cor_texto_por_fundo(cor: str | None) -> str:
    cor = (cor or "").strip()
    if len(cor) != 7 or not cor.startswith("#"):
        return "#f8fafc"

    try:
        r = int(cor[1:3], 16)
        g = int(cor[3:5], 16)
        b = int(cor[5:7], 16)
    except ValueError:
        return "#f8fafc"

    luminancia = (0.299 * r) + (0.587 * g) + (0.114 * b)
    return "#111827" if luminancia > 170 else "#f8fafc"


def _montar_contexto_financeiro(mes: int, ano: int, inicio: date, fim: date, pessoa_dashboard: str) -> dict:
    configuracao_sistema, _ = ConfiguracaoSistema.objects.get_or_create(pk=1)

    lancamentos_mes = Lancamento.objects.filter(data__range=(inicio, fim))
    if pessoa_dashboard:
        lancamentos_mes = lancamentos_mes.filter(pessoa=pessoa_dashboard)

    parcelas_mes = ParcelaLancamento.objects.select_related("lancamento", "lancamento__categoria", "lancamento__cartao").filter(
        competencia__range=(inicio, fim),
        lancamento__forma_pagamento__codigo=FormaPagamento.Codigo.CREDITO,
        lancamento__cartao__isnull=False,
    )
    if pessoa_dashboard:
        parcelas_mes = parcelas_mes.filter(lancamento__pessoa=pessoa_dashboard)

    total_parcelas_pagar_mes = parcelas_mes.aggregate(total=Sum("valor_parcela"))["total"] or Decimal("0")

    total_receitas = lancamentos_mes.filter(tipo=Lancamento.Tipo.RECEITA).aggregate(total=Sum("valor"))["total"] or Decimal("0")
    total_despesas_credito = parcelas_mes.aggregate(total=Sum("valor_parcela"))["total"] or Decimal("0")
    total_despesas_nao_credito = (
        lancamentos_mes.filter(tipo=Lancamento.Tipo.DESPESA)
        .exclude(forma_pagamento__codigo=FormaPagamento.Codigo.CREDITO)
        .aggregate(total=Sum("valor"))["total"]
        or Decimal("0")
    )
    total_despesas = total_despesas_credito + total_despesas_nao_credito

    data_referencia_saldo = configuracao_sistema.data_referencia_saldo
    saldo_inicial = configuracao_sistema.saldo_inicial or Decimal("0")
    receitas_acumuladas = Decimal("0")
    despesas_nao_credito_acumuladas = Decimal("0")
    despesas_credito_acumuladas = Decimal("0")
    if fim >= data_referencia_saldo:
        lancamentos_acumulados = Lancamento.objects.filter(data__range=(data_referencia_saldo, fim))
        parcelas_acumuladas = ParcelaLancamento.objects.filter(
            competencia__range=(data_referencia_saldo, fim),
            lancamento__forma_pagamento__codigo=FormaPagamento.Codigo.CREDITO,
            lancamento__cartao__isnull=False,
        )
        if pessoa_dashboard:
            lancamentos_acumulados = lancamentos_acumulados.filter(pessoa=pessoa_dashboard)
            parcelas_acumuladas = parcelas_acumuladas.filter(lancamento__pessoa=pessoa_dashboard)

        receitas_acumuladas = (
            lancamentos_acumulados.filter(tipo=Lancamento.Tipo.RECEITA).aggregate(total=Sum("valor"))["total"] or Decimal("0")
        )
        despesas_nao_credito_acumuladas = (
            lancamentos_acumulados.filter(tipo=Lancamento.Tipo.DESPESA)
            .exclude(forma_pagamento__codigo=FormaPagamento.Codigo.CREDITO)
            .aggregate(total=Sum("valor"))["total"]
            or Decimal("0")
        )
        despesas_credito_acumuladas = parcelas_acumuladas.aggregate(total=Sum("valor_parcela"))["total"] or Decimal("0")
    saldo_acumulado = saldo_inicial + receitas_acumuladas - despesas_nao_credito_acumuladas - despesas_credito_acumuladas

    totais_categoria_competencia: dict[int, dict] = {}
    despesas_nao_credito = lancamentos_mes.filter(tipo=Lancamento.Tipo.DESPESA).exclude(
        forma_pagamento__codigo=FormaPagamento.Codigo.CREDITO
    )
    for item in despesas_nao_credito.values("categoria__id", "categoria__nome", "categoria__cor").annotate(total=Sum("valor")):
        cat_id = item["categoria__id"] or 0
        if cat_id not in totais_categoria_competencia:
            totais_categoria_competencia[cat_id] = {
                "nome": item["categoria__nome"] or "Sem categoria",
                "cor": item["categoria__cor"] or "#9CA3AF",
                "total": Decimal("0"),
            }
        totais_categoria_competencia[cat_id]["total"] += item["total"] or Decimal("0")

    for item in parcelas_mes.values(
        "lancamento__categoria__id",
        "lancamento__categoria__nome",
        "lancamento__categoria__cor",
    ).annotate(total=Sum("valor_parcela")):
        cat_id = item["lancamento__categoria__id"] or 0
        if cat_id not in totais_categoria_competencia:
            totais_categoria_competencia[cat_id] = {
                "nome": item["lancamento__categoria__nome"] or "Sem categoria",
                "cor": item["lancamento__categoria__cor"] or "#9CA3AF",
                "total": Decimal("0"),
            }
        totais_categoria_competencia[cat_id]["total"] += item["total"] or Decimal("0")

    despesas_competencia = sorted(totais_categoria_competencia.values(), key=lambda kv: kv["total"], reverse=True)[:8]
    labels_categoria_competencia = [item["nome"] for item in despesas_competencia]
    valores_categoria_competencia = [float(item["total"]) for item in despesas_competencia]
    cores_categoria_competencia = [item["cor"] for item in despesas_competencia]
    total_categoria_competencia = sum((item["total"] for item in totais_categoria_competencia.values()), Decimal("0"))

    totais_categoria_compras: dict[int, dict] = {}
    compras_mes = lancamentos_mes.filter(tipo=Lancamento.Tipo.DESPESA)
    for item in compras_mes.values("categoria__id", "categoria__nome", "categoria__cor").annotate(total=Sum("valor")):
        cat_id = item["categoria__id"] or 0
        if cat_id not in totais_categoria_compras:
            totais_categoria_compras[cat_id] = {
                "nome": item["categoria__nome"] or "Sem categoria",
                "cor": item["categoria__cor"] or "#9CA3AF",
                "total": Decimal("0"),
            }
        totais_categoria_compras[cat_id]["total"] += item["total"] or Decimal("0")

    despesas_compra = sorted(totais_categoria_compras.values(), key=lambda kv: kv["total"], reverse=True)[:8]
    labels_categoria_compra = [item["nome"] for item in despesas_compra]
    valores_categoria_compra = [float(item["total"]) for item in despesas_compra]
    cores_categoria_compra = [item["cor"] for item in despesas_compra]
    total_categoria_compra = sum((item["total"] for item in totais_categoria_compras.values()), Decimal("0"))

    lancamentos_confirmados_mes = lancamentos_mes.filter(confirmado=True)
    receitas_dia_map = {
        item["dia"]: item["total"]
        for item in lancamentos_confirmados_mes.filter(tipo=Lancamento.Tipo.RECEITA)
        .annotate(dia=ExtractDay("data"))
        .values("dia")
        .annotate(total=Sum("valor"))
    }
    despesas_dia_map = {
        item["dia"]: item["total"]
        for item in lancamentos_confirmados_mes.filter(tipo=Lancamento.Tipo.DESPESA)
        .annotate(dia=ExtractDay("data"))
        .values("dia")
        .annotate(total=Sum("valor"))
    }

    ultimo_dia = calendar.monthrange(ano, mes)[1]
    labels_dias = [str(dia) for dia in range(1, ultimo_dia + 1)]
    receitas_dia = []
    despesas_dia = []

    for dia in range(1, ultimo_dia + 1):
        receita = receitas_dia_map.get(dia, Decimal("0")) or Decimal("0")
        despesa = despesas_dia_map.get(dia, Decimal("0")) or Decimal("0")
        receitas_dia.append(float(receita))
        despesas_dia.append(float(despesa))

    labels_ano = [nome for _, nome in MESES_ANO]
    receitas_ano = []
    despesas_ano = []
    saldo_ano = []
    for mes_ref in range(1, 13):
        inicio_mes = date(ano, mes_ref, 1)
        fim_mes = date(ano, mes_ref, calendar.monthrange(ano, mes_ref)[1])

        lancamentos_mes_ano = Lancamento.objects.filter(data__range=(inicio_mes, fim_mes))
        if pessoa_dashboard:
            lancamentos_mes_ano = lancamentos_mes_ano.filter(pessoa=pessoa_dashboard)

        parcelas_mes_ano = ParcelaLancamento.objects.filter(
            competencia__range=(inicio_mes, fim_mes),
            lancamento__forma_pagamento__codigo=FormaPagamento.Codigo.CREDITO,
            lancamento__cartao__isnull=False,
        )
        if pessoa_dashboard:
            parcelas_mes_ano = parcelas_mes_ano.filter(lancamento__pessoa=pessoa_dashboard)

        receita_mes_ano = lancamentos_mes_ano.filter(tipo=Lancamento.Tipo.RECEITA).aggregate(total=Sum("valor"))["total"] or Decimal("0")
        despesa_mes_ano_nao_credito = (
            lancamentos_mes_ano.filter(tipo=Lancamento.Tipo.DESPESA)
            .exclude(forma_pagamento__codigo=FormaPagamento.Codigo.CREDITO)
            .aggregate(total=Sum("valor"))["total"]
            or Decimal("0")
        )
        despesa_mes_ano_credito = parcelas_mes_ano.aggregate(total=Sum("valor_parcela"))["total"] or Decimal("0")
        despesa_mes_ano = despesa_mes_ano_nao_credito + despesa_mes_ano_credito

        receitas_ano.append(float(receita_mes_ano))
        despesas_ano.append(float(despesa_mes_ano))
        saldo_ano.append(float(receita_mes_ano - despesa_mes_ano))

    gastos_categoria = {
        item["lancamento__categoria_id"]: item["total"]
        for item in parcelas_mes.values("lancamento__categoria_id").annotate(total=Sum("valor_parcela"))
    }
    alertas_limite = []
    for categoria in Categoria.objects.exclude(limite_mensal__isnull=True):
        limite = categoria.limite_mensal or Decimal("0")
        if limite <= 0:
            continue

        gasto = gastos_categoria.get(categoria.id, Decimal("0")) or Decimal("0")
        percentual = (gasto / limite * 100) if limite > 0 else Decimal("0")

        if percentual >= 100:
            status = "ultrapassado"
            status_label = "Limite ultrapassado"
        elif percentual >= 80:
            status = "atencao"
            status_label = "Perto do limite"
        else:
            status = "ok"
            status_label = "Dentro do limite"

        alertas_limite.append(
            {
                "categoria": categoria,
                "gasto": gasto,
                "limite": limite,
                "percentual": float(percentual),
                "status": status,
                "status_label": status_label,
            }
        )
    alertas_limite.sort(key=lambda item: item["percentual"], reverse=True)

    proximo_mes_ref = add_months(date(ano, mes, 1), 1)
    proxima_fatura_raw = list(
        ParcelaLancamento.objects.filter(
            competencia__year=proximo_mes_ref.year,
            competencia__month=proximo_mes_ref.month,
            lancamento__cartao__isnull=False,
            **({"lancamento__pessoa": pessoa_dashboard} if pessoa_dashboard else {}),
        )
        .values("lancamento__cartao_id", "lancamento__cartao__nome", "lancamento__cartao__cor", "lancamento__cartao__dia_vencimento")
        .annotate(total=Sum("valor_parcela"))
        .order_by("-total")
    )
    proxima_fatura = []
    for item in proxima_fatura_raw:
        cor = item.get("lancamento__cartao__cor") or "#334155"
        proxima_fatura.append(
            {
                "cartao_id": item.get("lancamento__cartao_id"),
                "nome": item.get("lancamento__cartao__nome"),
                "cor": cor,
                "cor_texto": _cor_texto_por_fundo(cor),
                "dia_vencimento": item.get("lancamento__cartao__dia_vencimento") or 0,
                "total": item.get("total") or Decimal("0"),
            }
        )

    proxima_fatura.sort(key=lambda x: x["total"], reverse=True)
    total_proxima_fatura = sum((item["total"] for item in proxima_fatura), Decimal("0"))

    compras_cartao_mes = list(
        lancamentos_mes.filter(
            tipo=Lancamento.Tipo.DESPESA,
            forma_pagamento__codigo=FormaPagamento.Codigo.CREDITO,
            cartao__isnull=False,
        )
        .values("cartao_id", "cartao__nome", "cartao__cor", "cartao__dia_vencimento")
        .annotate(total=Sum("valor"))
        .order_by("-total")
    )
    parcelas_cartao_mes = list(
        parcelas_mes.values(
            "lancamento__cartao_id",
            "lancamento__cartao__nome",
            "lancamento__cartao__cor",
            "lancamento__cartao__dia_vencimento",
        )
        .annotate(total=Sum("valor_parcela"))
        .order_by("-total")
    )

    cartoes_map: dict[int, dict] = {}
    for item in compras_cartao_mes:
        cartao_id = item["cartao_id"]
        cor = item["cartao__cor"] or "#334155"
        cartoes_map.setdefault(
            cartao_id,
            {
                "cartao_id": cartao_id,
                "nome": item["cartao__nome"] or "Cartão",
                "cor": cor,
                "cor_texto": _cor_texto_por_fundo(cor),
                "dia_vencimento": item["cartao__dia_vencimento"] or 0,
                "compra_mes": Decimal("0"),
                "parcela_mes": Decimal("0"),
                "proxima_fatura": Decimal("0"),
            },
        )
        cartoes_map[cartao_id]["compra_mes"] = item["total"] or Decimal("0")

    for item in parcelas_cartao_mes:
        cartao_id = item["lancamento__cartao_id"]
        cor = item["lancamento__cartao__cor"] or "#334155"
        cartoes_map.setdefault(
            cartao_id,
            {
                "cartao_id": cartao_id,
                "nome": item["lancamento__cartao__nome"] or "Cartão",
                "cor": cor,
                "cor_texto": _cor_texto_por_fundo(cor),
                "dia_vencimento": item["lancamento__cartao__dia_vencimento"] or 0,
                "compra_mes": Decimal("0"),
                "parcela_mes": Decimal("0"),
                "proxima_fatura": Decimal("0"),
            },
        )
        cartoes_map[cartao_id]["parcela_mes"] = item["total"] or Decimal("0")

    for item in proxima_fatura:
        cartao_id = item["cartao_id"]
        cartoes_map.setdefault(
            cartao_id,
            {
                "cartao_id": cartao_id,
                "nome": item["nome"] or "Cartão",
                "cor": item["cor"],
                "cor_texto": item["cor_texto"],
                "dia_vencimento": item["dia_vencimento"] or 0,
                "compra_mes": Decimal("0"),
                "parcela_mes": Decimal("0"),
                "proxima_fatura": Decimal("0"),
            },
        )
        cartoes_map[cartao_id]["proxima_fatura"] = item["total"] or Decimal("0")

    resumo_cartoes = sorted(
        cartoes_map.values(),
        key=lambda x: (x["parcela_mes"], x["compra_mes"], x["proxima_fatura"]),
        reverse=True,
    )
    cartoes_proximos_vencimento = sorted(
        [item for item in resumo_cartoes if item["parcela_mes"] > 0],
        key=lambda x: (x["dia_vencimento"], -float(x["parcela_mes"])),
    )

    lancamentos_recentes = Lancamento.objects.select_related("categoria", "forma_pagamento").all()
    if pessoa_dashboard:
        lancamentos_recentes = lancamentos_recentes.filter(pessoa=pessoa_dashboard)
    gastos_resumo_mes = (
        lancamentos_mes.filter(tipo=Lancamento.Tipo.DESPESA)
        .select_related("forma_pagamento")
        .order_by("-data", "-id")
    )

    return {
        "mes": mes,
        "ano": ano,
        "pessoa_dashboard": pessoa_dashboard,
        "meses": MESES_ANO,
        "anos": range(date.today().year - 3, date.today().year + 3),
        "total_receitas": total_receitas,
        "total_despesas": total_despesas,
        "saldo_acumulado": saldo_acumulado,
        "labels_categoria_competencia": labels_categoria_competencia,
        "valores_categoria_competencia": valores_categoria_competencia,
        "cores_categoria_competencia": cores_categoria_competencia,
        "labels_categoria_compra": labels_categoria_compra,
        "valores_categoria_compra": valores_categoria_compra,
        "cores_categoria_compra": cores_categoria_compra,
        "total_categoria_competencia": total_categoria_competencia,
        "total_categoria_compra": total_categoria_compra,
        "labels_dias": labels_dias,
        "receitas_dia": receitas_dia,
        "despesas_dia": despesas_dia,
        "labels_ano": labels_ano,
        "receitas_ano": receitas_ano,
        "despesas_ano": despesas_ano,
        "saldo_ano": saldo_ano,
        "lancamentos_recentes": lancamentos_recentes[:10],
        "gastos_resumo_mes": gastos_resumo_mes,
        "parcelas_pagar_mes": parcelas_mes[:12],
        "total_parcelas_pagar_mes": total_parcelas_pagar_mes,
        "alertas_limite": alertas_limite,
        "categorias_estouradas": [item for item in alertas_limite if item["status"] != "ok"],
        "proxima_fatura": proxima_fatura,
        "total_proxima_fatura": total_proxima_fatura,
        "proximo_mes_ref": proximo_mes_ref,
        "resumo_cartoes": resumo_cartoes,
        "cartoes_proximos_vencimento": cartoes_proximos_vencimento,
    }


@maybe_login_required
def dashboard(request: HttpRequest) -> HttpResponse:
    garantir_formas_padrao()
    mes, ano, inicio, fim = _periodo_selecionado(request)
    gerar_lancamentos_recorrentes(max(date.today(), fim))
    pessoa_dashboard = request.GET.get("pessoa", request.POST.get("pessoa", ""))
    if pessoa_dashboard not in {"", Lancamento.Pessoa.PESSOA_1, Lancamento.Pessoa.PESSOA_2}:
        pessoa_dashboard = ""
    contexto = _montar_contexto_financeiro(mes, ano, inicio, fim, pessoa_dashboard)
    return render(request, "controle/dashboard.html", contexto)


@maybe_login_required
def resumo_financeiro(request: HttpRequest) -> HttpResponse:
    garantir_formas_padrao()
    mes, ano, inicio, fim = _periodo_selecionado(request)
    gerar_lancamentos_recorrentes(max(date.today(), fim))
    pessoa_dashboard = request.GET.get("pessoa", request.POST.get("pessoa", ""))
    if pessoa_dashboard not in {"", Lancamento.Pessoa.PESSOA_1, Lancamento.Pessoa.PESSOA_2}:
        pessoa_dashboard = ""

    contexto = _montar_contexto_financeiro(mes, ano, inicio, fim, pessoa_dashboard)
    return render(request, "controle/resumo.html", contexto)


@maybe_login_required
def configuracoes_view(request: HttpRequest) -> HttpResponse:
    configuracao_sistema, _ = ConfiguracaoSistema.objects.get_or_create(pk=1)
    saldo_inicial_form = ConfiguracaoSistemaForm(
        request.POST or None,
        instance=configuracao_sistema,
        prefix="saldo_inicial",
    )

    if request.method == "POST" and request.POST.get("form_tipo") == "saldo_inicial":
        if saldo_inicial_form.is_valid():
            saldo_inicial_form.save()
            messages.success(request, "Saldo inicial atualizado com sucesso.")
            return redirect("/configuracoes/")
        messages.error(request, "Não foi possível salvar o saldo inicial. Verifique os campos destacados.")

    return render(
        request,
        "controle/configuracoes.html",
        {
            "saldo_inicial_form": saldo_inicial_form,
            "saldo_inicial": configuracao_sistema.saldo_inicial,
            "data_referencia_saldo": configuracao_sistema.data_referencia_saldo,
        },
    )


@maybe_login_required
def lancamentos_view(request: HttpRequest) -> HttpResponse:
    garantir_formas_padrao()
    if request.method == "GET" and ("mes" not in request.GET or "ano" not in request.GET):
        params = request.GET.copy()
        hoje = date.today()
        params["mes"] = str(hoje.month)
        params["ano"] = str(hoje.year)
        return redirect(f"/lancamentos/?{params.urlencode()}")

    mes, ano, inicio, fim = _periodo_selecionado(request)
    gerar_lancamentos_recorrentes(max(date.today(), fim))
    busca_global = (request.GET.get("q") or "").strip()
    queryset = Lancamento.objects.select_related("categoria", "forma_pagamento", "cartao")
    if not busca_global:
        queryset = queryset.filter(data__range=(inicio, fim))

    tipo = request.GET.get("tipo")
    pessoa = request.GET.get("pessoa")
    categoria = request.GET.get("categoria")
    forma_pagamento = request.GET.get("forma_pagamento")
    confirmacao = request.GET.get("confirmacao")
    data_filtro = request.GET.get("data")
    busca = request.GET.get("busca")

    if busca_global:
        filtro_global = (
            Q(descricao__icontains=busca_global)
            | Q(observacao__icontains=busca_global)
            | Q(categoria__nome__icontains=busca_global)
            | Q(cartao__nome__icontains=busca_global)
            | Q(forma_pagamento__nome__icontains=busca_global)
        )
        texto_numero = busca_global.replace("R$", "").replace(" ", "").replace(".", "").replace(",", ".")
        try:
            valor_busca = Decimal(texto_numero)
            filtro_global |= Q(valor=valor_busca)
        except Exception:
            pass
        queryset = queryset.filter(filtro_global)

    if tipo in {Lancamento.Tipo.RECEITA, Lancamento.Tipo.DESPESA}:
        queryset = queryset.filter(tipo=tipo)
    if pessoa in {Lancamento.Pessoa.AMBOS, Lancamento.Pessoa.PESSOA_1, Lancamento.Pessoa.PESSOA_2}:
        queryset = queryset.filter(pessoa=pessoa)
    if categoria and categoria.isdigit():
        queryset = queryset.filter(categoria_id=int(categoria))
    if forma_pagamento and forma_pagamento.isdigit():
        queryset = queryset.filter(forma_pagamento_id=int(forma_pagamento))
    if confirmacao == "confirmado":
        queryset = queryset.filter(confirmado=True)
    elif confirmacao == "previsto":
        queryset = queryset.filter(confirmado=False)
    if data_filtro:
        queryset = queryset.filter(data=data_filtro)
    if busca:
        queryset = queryset.filter(descricao__icontains=busca)

    total_valor_consulta = queryset.aggregate(total=Sum("valor"))["total"] or Decimal("0")

    form = LancamentoForm(request.POST or None)
    if request.method == "POST" and request.POST.get("form_tipo") == "lancamento":
        if form.is_valid():
            lancamento = form.save()
            lancamento.gerar_parcelas()
            messages.success(request, "Movimentação registrada com sucesso.")
            return redirect(f"/lancamentos/?mes={mes}&ano={ano}")
        messages.error(request, "Não foi possível salvar a movimentação. Verifique os campos destacados.")

    contexto = {
        "mes": mes,
        "ano": ano,
        "meses": MESES_ANO,
        "anos": range(date.today().year - 3, date.today().year + 3),
        "lancamentos": queryset,
        "lancamento_form": form,
        "categorias": Categoria.objects.all(),
        "formas_pagamento": FormaPagamento.objects.filter(ativo=True),
        "tipo_filtro": tipo or "",
        "pessoa_filtro": pessoa or "",
        "categoria_filtro": categoria or "",
        "forma_pagamento_filtro": forma_pagamento or "",
        "confirmacao_filtro": confirmacao or "",
        "data_filtro": data_filtro or "",
        "busca_filtro": busca or "",
        "busca_global": busca_global,
        "total_valor_consulta": total_valor_consulta,
        "current_path": request.get_full_path(),
    }
    return render(request, "controle/lancamentos.html", contexto)


@maybe_login_required
def editar_lancamento(request: HttpRequest, lancamento_id: int) -> HttpResponse:
    garantir_formas_padrao()
    lancamento = get_object_or_404(Lancamento, id=lancamento_id)
    next_url = request.GET.get("next") or request.POST.get("next")

    form = LancamentoForm(request.POST or None, instance=lancamento)
    if request.method == "POST":
        if form.is_valid():
            lancamento = form.save()
            lancamento.gerar_parcelas()
            messages.success(request, "Movimentação atualizada com sucesso.")
            if next_url:
                return redirect(next_url)
            return redirect(f"/lancamentos/?mes={lancamento.data.month}&ano={lancamento.data.year}")
        messages.error(request, "Não foi possível salvar as alterações. Verifique os campos destacados.")

    return render(
        request,
        "controle/editar_lancamento.html",
        {
            "lancamento": lancamento,
            "form": form,
            "next_url": next_url or "",
        },
    )


@require_POST
@maybe_login_required
def remover_lancamento(request: HttpRequest, lancamento_id: int) -> HttpResponse:
    lancamento = get_object_or_404(Lancamento, id=lancamento_id)
    lancamento.delete()
    messages.success(request, "Movimentação removida.")
    return redirect(request.META.get("HTTP_REFERER", "/lancamentos/"))


@require_POST
@maybe_login_required
def alternar_confirmacao_lancamento(request: HttpRequest, lancamento_id: int) -> HttpResponse:
    lancamento = get_object_or_404(Lancamento, id=lancamento_id)
    lancamento.confirmado = not lancamento.confirmado
    lancamento.save(update_fields=["confirmado", "atualizado_em"])
    status = "confirmada" if lancamento.confirmado else "marcada como prevista"
    messages.success(request, f"Movimentação {status}.")
    return redirect(request.META.get("HTTP_REFERER", "/lancamentos/"))


@maybe_login_required
def categorias_view(request: HttpRequest) -> HttpResponse:
    form = CategoriaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Categoria salva com sucesso.")
        return redirect("/categorias/")

    contexto = {
        "form": form,
        "categorias": Categoria.objects.all(),
    }
    return render(request, "controle/categorias.html", contexto)


@maybe_login_required
def editar_categoria(request: HttpRequest, categoria_id: int) -> HttpResponse:
    categoria = get_object_or_404(Categoria, id=categoria_id)
    form = CategoriaForm(request.POST or None, instance=categoria)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Categoria atualizada com sucesso.")
        return redirect("/categorias/")

    return render(
        request,
        "controle/editar_categoria.html",
        {
            "form": form,
            "categoria": categoria,
        },
    )


@require_POST
@maybe_login_required
def remover_categoria(request: HttpRequest, categoria_id: int) -> HttpResponse:
    categoria = get_object_or_404(Categoria, id=categoria_id)
    categoria.delete()
    messages.success(request, "Categoria removida.")
    return redirect("/categorias/")


@maybe_login_required
def cartoes_view(request: HttpRequest) -> HttpResponse:
    form = CartaoCreditoForm(request.POST or None)
    if request.method == "POST" and request.POST.get("form_tipo") == "cartao":
        if form.is_valid():
            form.save()
            messages.success(request, "Cartão salvo com sucesso.")
            return redirect("/cartoes/")

    return render(
        request,
        "controle/cartoes.html",
        {
            "form": form,
            "cartoes": CartaoCredito.objects.all(),
        },
    )


@maybe_login_required
def recorrencias_view(request: HttpRequest) -> HttpResponse:
    garantir_formas_padrao()
    form = RecorrenciaForm(request.POST or None)
    if request.method == "POST" and request.POST.get("form_tipo") == "recorrencia":
        if form.is_valid():
            form.save()
            messages.success(request, "Regra recorrente salva com sucesso.")
            return redirect("/recorrencias/")
        messages.error(request, "Não foi possível salvar a regra recorrente. Verifique os campos.")

    return render(
        request,
        "controle/recorrencias.html",
        {
            "form": form,
            "recorrencias": RecorrenciaMensal.objects.select_related("categoria", "forma_pagamento", "cartao").all(),
        },
    )


@maybe_login_required
def editar_recorrencia(request: HttpRequest, recorrencia_id: int) -> HttpResponse:
    recorrencia = get_object_or_404(RecorrenciaMensal, id=recorrencia_id)
    form = RecorrenciaForm(request.POST or None, instance=recorrencia)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Regra recorrente atualizada com sucesso.")
        return redirect("/recorrencias/")

    return render(
        request,
        "controle/editar_recorrencia.html",
        {
            "form": form,
            "recorrencia": recorrencia,
        },
    )


@require_POST
@maybe_login_required
def remover_recorrencia(request: HttpRequest, recorrencia_id: int) -> HttpResponse:
    recorrencia = get_object_or_404(RecorrenciaMensal, id=recorrencia_id)
    recorrencia.delete()
    messages.success(request, "Regra recorrente removida.")
    return redirect("/recorrencias/")


@maybe_login_required
def editar_cartao(request: HttpRequest, cartao_id: int) -> HttpResponse:
    cartao = get_object_or_404(CartaoCredito, id=cartao_id)
    form = CartaoCreditoForm(request.POST or None, instance=cartao)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Cartão atualizado com sucesso.")
        return redirect("/cartoes/")

    return render(
        request,
        "controle/editar_cartao.html",
        {
            "form": form,
            "cartao": cartao,
        },
    )


@require_POST
@maybe_login_required
def remover_cartao(request: HttpRequest, cartao_id: int) -> HttpResponse:
    cartao = get_object_or_404(CartaoCredito, id=cartao_id)
    cartao.delete()
    messages.success(request, "Cartão removido.")
    return redirect("/cartoes/")
