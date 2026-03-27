from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


def add_months(base_date: date, months: int) -> date:
    month_index = (base_date.month - 1) + months
    year = base_date.year + (month_index // 12)
    month = (month_index % 12) + 1
    return date(year, month, 1)


class Categoria(models.Model):
    nome = models.CharField(max_length=80, unique=True)
    cor = models.CharField(max_length=7, default="#9CA3AF")
    limite_mensal = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    class Meta:
        ordering = ["nome"]
        verbose_name_plural = "Categorias"

    def __str__(self):
        return self.nome


class FormaPagamento(models.Model):
    class Codigo(models.TextChoices):
        PIX = "PIX", "PIX"
        DINHEIRO = "DINHEIRO", "Dinheiro"
        DEBITO = "DEBITO", "Débito"
        CREDITO = "CREDITO", "Crédito"
        BOLETO = "BOLETO", "Boleto"
        TRANSFERENCIA = "TRANSFERENCIA", "Transferência"
        OUTRO = "OUTRO", "Outro"

    nome = models.CharField(max_length=40)
    codigo = models.CharField(max_length=20, choices=Codigo.choices, unique=True)
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nome"]
        verbose_name_plural = "Formas de pagamento"

    def __str__(self):
        return self.nome


class CartaoCredito(models.Model):
    nome = models.CharField(max_length=80, unique=True)
    cor = models.CharField(max_length=7, default="#334155")
    dia_fechamento = models.PositiveSmallIntegerField(default=10)
    dia_vencimento = models.PositiveSmallIntegerField(default=20)
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nome"]
        verbose_name_plural = "Cartões de Crédito"

    def __str__(self):
        return self.nome

    @property
    def cor_texto(self) -> str:
        cor = (self.cor or "").strip()
        if len(cor) != 7 or not cor.startswith("#"):
            return "#ffffff"

        try:
            r = int(cor[1:3], 16)
            g = int(cor[3:5], 16)
            b = int(cor[5:7], 16)
        except ValueError:
            return "#ffffff"

        luminancia = (0.299 * r) + (0.587 * g) + (0.114 * b)
        return "#111827" if luminancia > 170 else "#f8fafc"

    def clean(self):
        if not 1 <= self.dia_fechamento <= 31:
            raise ValidationError("Dia de fechamento deve ser entre 1 e 31.")
        if not 1 <= self.dia_vencimento <= 31:
            raise ValidationError("Dia de vencimento deve ser entre 1 e 31.")


class RecorrenciaMensal(models.Model):
    descricao = models.CharField(max_length=150)
    categoria = models.ForeignKey(
        Categoria,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorrencias",
    )
    tipo = models.CharField(max_length=10, choices=(("RECEITA", "Entrada"), ("DESPESA", "Saída")))
    pessoa = models.CharField(
        max_length=10,
        choices=(("AMBOS", "Ambos"), ("PESSOA_1", "Pessoa 1"), ("PESSOA_2", "Pessoa 2")),
        default="AMBOS",
    )
    forma_pagamento = models.ForeignKey(
        FormaPagamento,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorrencias",
    )
    cartao = models.ForeignKey(
        CartaoCredito,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorrencias",
    )
    quantidade_parcelas = models.PositiveSmallIntegerField(default=1)
    valor = models.DecimalField(max_digits=12, decimal_places=2)
    dia_vencimento = models.PositiveSmallIntegerField(default=1)
    data_inicio = models.DateField(default=date.today)
    data_fim = models.DateField(null=True, blank=True)
    observacao = models.TextField(blank=True)
    ativo = models.BooleanField(default=True)
    ultimo_mes_gerado = models.DateField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["descricao", "id"]
        verbose_name_plural = "Regras recorrentes"

    def __str__(self):
        return self.descricao


class Lancamento(models.Model):
    class Tipo(models.TextChoices):
        RECEITA = "RECEITA", "Entrada"
        DESPESA = "DESPESA", "Saída"

    class Pessoa(models.TextChoices):
        AMBOS = "AMBOS", "Ambos"
        PESSOA_1 = "PESSOA_1", "Pessoa 1"
        PESSOA_2 = "PESSOA_2", "Pessoa 2"

    descricao = models.CharField(max_length=150)
    categoria = models.ForeignKey(
        Categoria,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="lancamentos",
    )
    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    pessoa = models.CharField(max_length=10, choices=Pessoa.choices, default=Pessoa.AMBOS)
    forma_pagamento = models.ForeignKey(
        FormaPagamento,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="lancamentos",
    )
    cartao = models.ForeignKey(
        CartaoCredito,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="lancamentos",
    )
    quantidade_parcelas = models.PositiveSmallIntegerField(default=1)
    valor = models.DecimalField(max_digits=12, decimal_places=2)
    data = models.DateField()
    observacao = models.TextField(blank=True)
    confirmado = models.BooleanField(default=True)
    recorrencia = models.ForeignKey(
        RecorrenciaMensal,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="lancamentos_gerados",
    )
    referencia_mes = models.DateField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-data", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["recorrencia", "referencia_mes"],
                condition=Q(recorrencia__isnull=False),
                name="uniq_lancamento_recorrencia_mes",
            )
        ]

    def __str__(self):
        return f"{self.descricao} - R$ {self.valor}"

    @property
    def is_credito(self) -> bool:
        return bool(self.forma_pagamento and self.forma_pagamento.codigo == FormaPagamento.Codigo.CREDITO)

    def competencia_primeira_parcela(self) -> date:
        data_compra = self.data
        if self.is_credito and self.cartao:
            if data_compra.day > (self.cartao.dia_fechamento or 10):
                return add_months(date(data_compra.year, data_compra.month, 1), 1)
        return date(data_compra.year, data_compra.month, 1)

    def gerar_parcelas(self):
        ParcelaLancamento.objects.filter(lancamento=self).delete()

        if self.tipo != Lancamento.Tipo.DESPESA:
            return

        qtd = max(1, int(self.quantidade_parcelas or 1))
        base = self.competencia_primeira_parcela()
        valor_total = Decimal(self.valor)
        valor_base = (valor_total / qtd).quantize(Decimal("0.01"))
        acumulado = Decimal("0.00")

        for i in range(1, qtd + 1):
            valor_parcela = valor_base
            if i == qtd:
                valor_parcela = valor_total - acumulado
            acumulado += valor_parcela

            ParcelaLancamento.objects.create(
                lancamento=self,
                numero_parcela=i,
                total_parcelas=qtd,
                valor_parcela=valor_parcela,
                competencia=add_months(base, i - 1),
            )


class ParcelaLancamento(models.Model):
    lancamento = models.ForeignKey(Lancamento, on_delete=models.CASCADE, related_name="parcelas")
    numero_parcela = models.PositiveSmallIntegerField()
    total_parcelas = models.PositiveSmallIntegerField()
    valor_parcela = models.DecimalField(max_digits=12, decimal_places=2)
    competencia = models.DateField()
    pago = models.BooleanField(default=False)

    class Meta:
        ordering = ["competencia", "lancamento_id", "numero_parcela"]
        unique_together = ("lancamento", "numero_parcela")
        verbose_name_plural = "Parcelas de lancamento"

    def __str__(self):
        return f"{self.lancamento.descricao} {self.numero_parcela}/{self.total_parcelas}"


class MetaMensal(models.Model):
    ano = models.PositiveIntegerField()
    mes = models.PositiveSmallIntegerField()
    limite_despesas = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    meta_poupanca = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("ano", "mes")
        ordering = ["-ano", "-mes"]

    def __str__(self):
        return f"Metas {self.mes:02d}/{self.ano}"


class ConfiguracaoSistema(models.Model):
    saldo_inicial = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    data_referencia_saldo = models.DateField(default=date.today)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Configuração do sistema"
        verbose_name_plural = "Configurações do sistema"

    def __str__(self):
        return f"Saldo inicial em {self.data_referencia_saldo:%d/%m/%Y}"

