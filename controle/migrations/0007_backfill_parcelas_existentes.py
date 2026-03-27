from django.db import migrations
from decimal import Decimal


def _add_months(base_date, months):
    month_index = (base_date.month - 1) + months
    year = base_date.year + (month_index // 12)
    month = (month_index % 12) + 1
    return base_date.replace(year=year, month=month, day=1)


def backfill_parcelas(apps, schema_editor):
    Lancamento = apps.get_model("controle", "Lancamento")
    ParcelaLancamento = apps.get_model("controle", "ParcelaLancamento")

    for lancamento in Lancamento.objects.filter(tipo="DESPESA"):
        if ParcelaLancamento.objects.filter(lancamento_id=lancamento.id).exists():
            continue

        qtd = max(1, int(lancamento.quantidade_parcelas or 1))
        base = lancamento.data.replace(day=1)

        is_credito = False
        if lancamento.forma_pagamento_id:
            forma = lancamento.forma_pagamento
            is_credito = bool(forma and forma.codigo == "CREDITO")

        if is_credito and lancamento.cartao_id:
            if lancamento.data.day <= lancamento.cartao.dia_fechamento:
                base = _add_months(base, 1)
            else:
                base = _add_months(base, 2)

        valor_total = Decimal(lancamento.valor)
        valor_base = (valor_total / qtd).quantize(Decimal("0.01"))
        acumulado = Decimal("0.00")
        for i in range(1, qtd + 1):
            valor_parcela = valor_base
            if i == qtd:
                valor_parcela = valor_total - acumulado
            acumulado += valor_parcela

            ParcelaLancamento.objects.create(
                lancamento_id=lancamento.id,
                numero_parcela=i,
                total_parcelas=qtd,
                valor_parcela=valor_parcela,
                competencia=_add_months(base, i - 1),
            )


def noop_reverse(apps, schema_editor):
    return


class Migration(migrations.Migration):

    dependencies = [
        ('controle', '0006_cartaocredito_formapagamento_and_more'),
    ]

    operations = [
        migrations.RunPython(backfill_parcelas, reverse_code=noop_reverse),
    ]
