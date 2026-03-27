from datetime import date
from decimal import Decimal, InvalidOperation

from django import forms

from .models import CartaoCredito, Categoria, ConfiguracaoSistema, FormaPagamento, Lancamento, RecorrenciaMensal


INPUT_CLASS = "input-control"
DATE_INPUT_CLASS = f"{INPUT_CLASS} js-date-picker"


def _parse_brl_money(valor: str, required: bool = True) -> Decimal | None:
    if valor is None:
        valor = ""

    texto = str(valor).strip()
    if not texto:
        if required:
            raise forms.ValidationError("Informe um valor.")
        return None

    texto = texto.replace("R$", "").replace(" ", "")
    texto = texto.replace(".", "").replace(",", ".")

    try:
        numero = Decimal(texto)
    except (InvalidOperation, ValueError):
        raise forms.ValidationError("Valor inválido. Use o formato R$ 0,00.")

    if numero < 0:
        raise forms.ValidationError("O valor não pode ser negativo.")
    return numero


def _format_brl_money(valor: Decimal | None) -> str:
    if valor is None:
        return ""
    valor = Decimal(valor).quantize(Decimal("0.01"))
    inteiro, decimal = f"{valor:.2f}".split(".")
    inteiro_com_ponto = f"{int(inteiro):,}".replace(",", ".")
    return f"R$ {inteiro_com_ponto},{decimal}"


class CategoriaForm(forms.ModelForm):
    limite_mensal = forms.CharField(
        required=False,
        widget=forms.TextInput(
            attrs={
                "class": f"{INPUT_CLASS} money-mask",
                "placeholder": "R$ 0,00",
                "inputmode": "numeric",
                "autocomplete": "off",
            }
        ),
    )

    class Meta:
        model = Categoria
        fields = ["nome", "cor", "limite_mensal"]
        widgets = {
            "cor": forms.TextInput(attrs={"type": "color", "class": INPUT_CLASS}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name not in {"cor", "limite_mensal"}:
                field.widget.attrs["class"] = INPUT_CLASS

        if self.instance and self.instance.pk:
            self.fields["limite_mensal"].initial = _format_brl_money(self.instance.limite_mensal)

    def clean_limite_mensal(self) -> Decimal | None:
        return _parse_brl_money(self.cleaned_data.get("limite_mensal"), required=False)


class CartaoCreditoForm(forms.ModelForm):
    class Meta:
        model = CartaoCredito
        fields = ["nome", "cor", "dia_fechamento", "dia_vencimento", "ativo"]
        widgets = {
            "nome": forms.TextInput(attrs={"class": INPUT_CLASS}),
            "cor": forms.TextInput(attrs={"type": "color", "class": INPUT_CLASS}),
            "dia_fechamento": forms.NumberInput(attrs={"class": INPUT_CLASS, "min": 1, "max": 31}),
            "dia_vencimento": forms.NumberInput(attrs={"class": INPUT_CLASS, "min": 1, "max": 31}),
        }


class ConfiguracaoSistemaForm(forms.ModelForm):
    saldo_inicial = forms.CharField(
        widget=forms.TextInput(
            attrs={
                "class": f"{INPUT_CLASS} money-mask",
                "placeholder": "R$ 0,00",
                "inputmode": "numeric",
                "autocomplete": "off",
            }
        )
    )

    class Meta:
        model = ConfiguracaoSistema
        fields = ["saldo_inicial", "data_referencia_saldo"]
        widgets = {
            "data_referencia_saldo": forms.DateInput(
                format="%Y-%m-%d",
                attrs={"type": "text", "class": DATE_INPUT_CLASS, "autocomplete": "off", "placeholder": "dd/mm/aaaa"},
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["saldo_inicial"].initial = _format_brl_money(self.instance.saldo_inicial)

    def clean_saldo_inicial(self) -> Decimal:
        valor = _parse_brl_money(self.cleaned_data.get("saldo_inicial"), required=True)
        if valor < 0:
            raise forms.ValidationError("O saldo inicial não pode ser negativo.")
        return valor


class LancamentoForm(forms.ModelForm):
    valor = forms.CharField(
        widget=forms.TextInput(
            attrs={
                "class": f"{INPUT_CLASS} money-mask",
                "placeholder": "R$ 0,00",
                "inputmode": "numeric",
                "autocomplete": "off",
            }
        )
    )

    class Meta:
        model = Lancamento
        fields = [
            "descricao",
            "tipo",
            "categoria",
            "pessoa",
            "forma_pagamento",
            "cartao",
            "quantidade_parcelas",
            "valor",
            "data",
            "observacao",
        ]
        widgets = {
            "data": forms.DateInput(
                format="%Y-%m-%d",
                attrs={"type": "text", "class": DATE_INPUT_CLASS, "autocomplete": "off", "placeholder": "dd/mm/aaaa"},
            ),
            "observacao": forms.Textarea(attrs={"rows": 2, "class": INPUT_CLASS}),
            "quantidade_parcelas": forms.NumberInput(attrs={"class": INPUT_CLASS, "min": 1, "max": 48}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name not in {"data", "observacao", "valor", "quantidade_parcelas"}:
                field.widget.attrs["class"] = INPUT_CLASS

        # Campos obrigatórios no cadastro/edição de lançamentos.
        self.fields["descricao"].required = True
        self.fields["tipo"].required = True
        self.fields["categoria"].required = True
        self.fields["pessoa"].required = True
        self.fields["forma_pagamento"].required = True
        self.fields["valor"].required = True
        self.fields["data"].required = True

        if not self.is_bound and not (self.instance and self.instance.pk):
            self.fields["data"].initial = date.today().isoformat()
            self.fields["quantidade_parcelas"].initial = 1

        if self.instance and self.instance.pk:
            self.fields["valor"].initial = _format_brl_money(self.instance.valor)

        self.fields["forma_pagamento"].queryset = FormaPagamento.objects.filter(ativo=True)
        self.fields["cartao"].queryset = CartaoCredito.objects.filter(ativo=True)

    def clean_valor(self) -> Decimal:
        valor = _parse_brl_money(self.cleaned_data.get("valor"), required=True)
        if valor <= 0:
            raise forms.ValidationError("O valor deve ser maior que zero.")
        return valor

    def clean_data(self):
        data_informada = self.cleaned_data.get("data")
        if data_informada and data_informada > date.today():
            raise forms.ValidationError("Não é permitido cadastrar movimentações com data futura.")
        return data_informada

    def clean(self):
        cleaned = super().clean()
        tipo = cleaned.get("tipo")
        forma = cleaned.get("forma_pagamento")
        cartao = cleaned.get("cartao")
        pessoa = cleaned.get("pessoa")
        qtd = cleaned.get("quantidade_parcelas") or 1

        if qtd < 1:
            self.add_error("quantidade_parcelas", "Informe pelo menos 1 parcela.")

        is_credito = bool(forma and forma.codigo == FormaPagamento.Codigo.CREDITO)
        if is_credito and tipo != Lancamento.Tipo.DESPESA:
            self.add_error("tipo", "Para cartão de crédito, a movimentação deve ser Saída.")
        if is_credito and not cartao:
            self.add_error("cartao", "Selecione o cartão para compras no crédito.")
        if is_credito and pessoa == Lancamento.Pessoa.AMBOS:
            self.add_error("pessoa", "Para compras no crédito, selecione Pessoa 1 ou Pessoa 2.")

        if not is_credito:
            cleaned["quantidade_parcelas"] = 1
            cleaned["cartao"] = None

        return cleaned


class RecorrenciaForm(forms.ModelForm):
    valor = forms.CharField(
        widget=forms.TextInput(
            attrs={
                "class": f"{INPUT_CLASS} money-mask",
                "placeholder": "R$ 0,00",
                "inputmode": "numeric",
                "autocomplete": "off",
            }
        )
    )

    class Meta:
        model = RecorrenciaMensal
        fields = [
            "descricao",
            "tipo",
            "categoria",
            "pessoa",
            "forma_pagamento",
            "cartao",
            "quantidade_parcelas",
            "valor",
            "dia_vencimento",
            "data_inicio",
            "data_fim",
            "observacao",
            "ativo",
        ]
        widgets = {
            "data_inicio": forms.DateInput(
                format="%Y-%m-%d",
                attrs={"type": "text", "class": DATE_INPUT_CLASS, "autocomplete": "off", "placeholder": "dd/mm/aaaa"},
            ),
            "data_fim": forms.DateInput(
                format="%Y-%m-%d",
                attrs={"type": "text", "class": DATE_INPUT_CLASS, "autocomplete": "off", "placeholder": "dd/mm/aaaa"},
            ),
            "observacao": forms.Textarea(attrs={"rows": 2, "class": INPUT_CLASS}),
            "quantidade_parcelas": forms.NumberInput(attrs={"class": INPUT_CLASS, "min": 1, "max": 48}),
            "dia_vencimento": forms.NumberInput(attrs={"class": INPUT_CLASS, "min": 1, "max": 31}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name not in {"data_inicio", "data_fim", "observacao", "valor", "quantidade_parcelas", "dia_vencimento"}:
                field.widget.attrs["class"] = INPUT_CLASS

        if not self.is_bound and not (self.instance and self.instance.pk):
            self.fields["data_inicio"].initial = date.today().isoformat()
            self.fields["quantidade_parcelas"].initial = 1
            self.fields["dia_vencimento"].initial = 1

        if self.instance and self.instance.pk:
            self.fields["valor"].initial = _format_brl_money(self.instance.valor)

        self.fields["forma_pagamento"].queryset = FormaPagamento.objects.filter(ativo=True)
        self.fields["cartao"].queryset = CartaoCredito.objects.filter(ativo=True)

    def clean_valor(self) -> Decimal:
        valor = _parse_brl_money(self.cleaned_data.get("valor"), required=True)
        if valor <= 0:
            raise forms.ValidationError("O valor deve ser maior que zero.")
        return valor

    def clean(self):
        cleaned = super().clean()
        tipo = cleaned.get("tipo")
        forma = cleaned.get("forma_pagamento")
        cartao = cleaned.get("cartao")
        pessoa = cleaned.get("pessoa")
        qtd = cleaned.get("quantidade_parcelas") or 1
        inicio = cleaned.get("data_inicio")
        fim = cleaned.get("data_fim")

        if fim and inicio and fim < inicio:
            self.add_error("data_fim", "A data fim deve ser maior ou igual à data início.")

        if qtd < 1:
            self.add_error("quantidade_parcelas", "Informe pelo menos 1 parcela.")

        is_credito = bool(forma and forma.codigo == FormaPagamento.Codigo.CREDITO)
        if is_credito and tipo != Lancamento.Tipo.DESPESA:
            self.add_error("tipo", "Para cartão de crédito, a movimentação deve ser Saída.")
        if is_credito and not cartao:
            self.add_error("cartao", "Selecione o cartão para compras no crédito.")
        if is_credito and pessoa == Lancamento.Pessoa.AMBOS:
            self.add_error("pessoa", "Para compras no crédito, selecione Pessoa 1 ou Pessoa 2.")

        if not is_credito:
            cleaned["quantidade_parcelas"] = 1
            cleaned["cartao"] = None

        return cleaned

