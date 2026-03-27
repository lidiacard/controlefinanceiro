# Controle Financeiro

Sistema web de gestão financeira desenvolvido com Django, com foco em controle mensal de entradas, saídas, cartões de crédito, recorrências e análise de gastos.

O projeto foi estruturado para demonstrar um fluxo completo de controle financeiro com movimentações, recorrências, cartões de crédito e leitura analítica do mês.

## Visão do projeto

Este sistema resolve um problema comum em controles financeiros: a diferença entre:

- compra realizada no mês
- parcela que vence no mês
- próxima fatura do cartão

Em vez de tratar tudo como uma planilha simples, a aplicação separa essas visões e oferece leitura operacional e analítica.

## Principais funcionalidades

- Cadastro de movimentações com:
  - descrição
  - categoria
  - pessoa
  - forma de pagamento
  - cartão de crédito
  - quantidade de parcelas
  - observação
  - status de confirmado ou previsto
- Controle de cartão de crédito com:
  - dia de fechamento
  - dia de vencimento
  - cores por cartão
- Geração automática de parcelas por competência
- Regras recorrentes para entradas e saídas mensais
- Dashboard analítico com:
  - entradas
  - saídas
  - saldo
  - alertas de limite por categoria
  - próximas faturas
  - parcelas do mês
  - análise por categoria
  - fluxo diário
  - visão anual
- Página separada de resumo financeiro com foco em leitura rápida
- Filtros por:
  - mês
  - ano
  - pessoa
  - categoria
  - forma de pagamento
  - status
  - busca textual
- Cadastro de categorias com limite mensal opcional
- Configuração de saldo inicial do sistema
- Interface dark mode com visual futurista

## Regras de negócio implementadas

### 1. Cartão de crédito por competência

Compras no crédito não entram no mês apenas pela data da compra.

O sistema calcula:

- **Compra feita no mês**: valor total da compra na data em que foi realizada
- **Parcela que vence no mês**: valor da parcela que impacta o mês atual
- **Próxima fatura**: parcelas previstas para o mês seguinte

Isso evita distorções comuns de controles simples.

### 2. Fechamento da fatura

A primeira competência de uma compra no crédito depende do dia da compra e do dia de fechamento do cartão.

Se a compra for feita após o fechamento, a primeira parcela passa para a competência do mês seguinte.

### 3. Previsto x Confirmado

Lançamentos e recorrências podem existir como:

- **Previstos**
- **Confirmados**

Isso permite separar planejamento do que realmente aconteceu.

### 4. Recorrências mensais

Regras recorrentes geram lançamentos futuros de forma controlada, respeitando:

- data de início
- data final opcional
- dia do lançamento
- pessoa
- forma de pagamento
- parcelamento

### 5. Saldo inicial do sistema

O sistema permite definir um saldo inicial com data de referência, usado como base para o saldo acumulado.

## Tecnologias

- Python 3.12
- Django 6
- SQLite no desenvolvimento
- PostgreSQL em ambiente de deploy
- Chart.js
- Flatpickr
- WhiteNoise
- Gunicorn

## Estrutura do projeto

```text
financeiro/              Configuração do projeto Django
controle/                App principal
templates/               Templates HTML
static/controle/css/     Estilos
static/controle/js/      Scripts front-end
```

Arquivos centrais:

- [controle/models.py](controle/models.py)
- [controle/views.py](controle/views.py)
- [controle/forms.py](controle/forms.py)
- [templates/controle/dashboard.html](templates/controle/dashboard.html)
- [templates/controle/resumo.html](templates/controle/resumo.html)

## Rodando localmente

1. Crie e ative um ambiente virtual

```bash
python -m venv venv
venv\Scripts\activate
```

2. Instale as dependências

```bash
python -m pip install -r requirements.txt
```

3. Execute as migrações

```bash
python manage.py migrate
```

4. Rode o servidor

```bash
python manage.py runserver
```

5. Acesse

```text
http://127.0.0.1:8000
```

> Nesta versão de portfólio, as páginas principais ficam acessíveis sem login. Se quiser testar a área administrativa do Django, crie um superusuário opcionalmente com `python manage.py createsuperuser`.

## Deploy

O projeto foi estruturado para deploy simples em hospedagem compatível com Django, incluindo:

- leitura de `DATABASE_URL`
- suporte a PostgreSQL
- uso de `WhiteNoise` para arquivos estáticos
- execução com `Gunicorn`

Configurações relevantes de ambiente:

- `DATABASE_URL`
- `SECRET_KEY`
- `DEBUG`
- `ALLOWED_HOSTS`
- `CSRF_TRUSTED_ORIGINS`

## Possíveis evoluções

- contas bancárias separadas por pessoa
- transferências entre contas
- exportação para CSV/Excel
- testes automatizados das regras de cartão e recorrência
- indicadores comparativos entre meses

