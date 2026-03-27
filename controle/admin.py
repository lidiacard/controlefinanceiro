from django.contrib import admin

from .models import CartaoCredito, Categoria, ConfiguracaoSistema, FormaPagamento, Lancamento, ParcelaLancamento


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ("nome", "limite_mensal")
    search_fields = ("nome",)


@admin.register(FormaPagamento)
class FormaPagamentoAdmin(admin.ModelAdmin):
    list_display = ("nome", "codigo", "ativo")
    list_filter = ("ativo", "codigo")
    search_fields = ("nome",)


@admin.register(CartaoCredito)
class CartaoCreditoAdmin(admin.ModelAdmin):
    list_display = ("nome", "dia_fechamento", "dia_vencimento", "ativo")
    list_filter = ("ativo",)
    search_fields = ("nome",)


@admin.register(Lancamento)
class LancamentoAdmin(admin.ModelAdmin):
    list_display = ("descricao", "tipo", "pessoa", "forma_pagamento", "cartao", "quantidade_parcelas", "valor", "data")
    list_filter = ("tipo", "pessoa", "forma_pagamento", "data")
    search_fields = ("descricao", "observacao")
    date_hierarchy = "data"


@admin.register(ParcelaLancamento)
class ParcelaLancamentoAdmin(admin.ModelAdmin):
    list_display = ("lancamento", "numero_parcela", "total_parcelas", "valor_parcela", "competencia", "pago")
    list_filter = ("competencia", "pago", "lancamento__cartao")
    search_fields = ("lancamento__descricao",)

@admin.register(ConfiguracaoSistema)
class ConfiguracaoSistemaAdmin(admin.ModelAdmin):
    list_display = ("saldo_inicial", "data_referencia_saldo", "atualizado_em")
