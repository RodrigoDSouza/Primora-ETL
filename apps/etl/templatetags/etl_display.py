"""Presentation filters for treated values in the ETL interface."""

from django import template

from apps.etl.presentation import format_phone

register = template.Library()
register.filter("telefone_apresentacao", format_phone)
