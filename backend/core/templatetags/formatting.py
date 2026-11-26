from django import template

register = template.Library()


@register.filter
def space_money(value):
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return value
    return f"{amount:,.0f}".replace(",", " ")
