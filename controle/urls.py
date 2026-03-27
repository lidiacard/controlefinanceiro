from django.urls import path

from . import views


urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("resumo/", views.resumo_financeiro, name="resumo_financeiro"),
    path("configuracoes/", views.configuracoes_view, name="configuracoes"),
    path("lancamentos/", views.lancamentos_view, name="lancamentos"),
    path("lancamentos/<int:lancamento_id>/editar/", views.editar_lancamento, name="editar_lancamento"),
    path("lancamentos/<int:lancamento_id>/remover/", views.remover_lancamento, name="remover_lancamento"),
    path("lancamentos/<int:lancamento_id>/confirmacao/", views.alternar_confirmacao_lancamento, name="alternar_confirmacao_lancamento"),
    path("categorias/", views.categorias_view, name="categorias"),
    path("categorias/<int:categoria_id>/editar/", views.editar_categoria, name="editar_categoria"),
    path("categorias/<int:categoria_id>/remover/", views.remover_categoria, name="remover_categoria"),
    path("cartoes/", views.cartoes_view, name="cartoes"),
    path("cartoes/<int:cartao_id>/editar/", views.editar_cartao, name="editar_cartao"),
    path("cartoes/<int:cartao_id>/remover/", views.remover_cartao, name="remover_cartao"),
    path("recorrencias/", views.recorrencias_view, name="recorrencias"),
    path("recorrencias/<int:recorrencia_id>/editar/", views.editar_recorrencia, name="editar_recorrencia"),
    path("recorrencias/<int:recorrencia_id>/remover/", views.remover_recorrencia, name="remover_recorrencia"),
]
