from rest_framework.pagination import PageNumberPagination


class ApiPagination(PageNumberPagination):
    page_size = 25
    # Não permitir listagens ilimitadas escolhidas pelo consumidor.
    page_size_query_param = None
