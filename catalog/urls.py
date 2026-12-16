from django.urls import path

from catalog import (
    views_auth,
    views_buyer,
    views_cart,
    views_lookup,
    views_presentations,
    views_promotions,
    views_refs,
    views_reports,
    views_sales,
    views_search,
    views_security,
    views_sqllog,
    views_supplies,
)

app_name = "catalog"

urlpatterns = [
    path("", views_auth.home, name="home"),
    path("login/", views_auth.login_view, name="login"),
    path("logout/", views_auth.logout_view, name="logout"),

    path("refs/", views_refs.refs_hub, name="refs_hub"),
    path("refs/<slug:table>/", views_refs.ref_list, name="ref_list"),
    path("refs/<slug:table>/add/", views_refs.ref_add, name="ref_add"),
    path("refs/<slug:table>/<int:pk>/edit/", views_refs.ref_edit, name="ref_edit"),
    path("refs/<slug:table>/<int:pk>/delete/", views_refs.ref_delete, name="ref_delete"),

    path("sales/", views_sales.sale_list, name="sale_list"),
    path("sales/create/", views_sales.sale_create, name="sale_create"),
    path("sales/<int:pk>/", views_sales.sale_detail, name="sale_detail"),
    path("sales/<int:pk>/items/add/", views_sales.sale_item_add, name="sale_item_add"),
    path("sales/<int:pk>/items/<int:item_id>/delete/", views_sales.sale_item_delete, name="sale_item_delete"),
    path("sales/<int:pk>/toggle/", views_sales.sale_toggle, name="sale_toggle"),
    path("sales/<int:pk>/delete/", views_sales.sale_delete, name="sale_delete"),

    path("supplies/", views_supplies.supply_list, name="supply_list"),
    path("supplies/create/", views_supplies.supply_create, name="supply_create"),
    path("supplies/<int:pk>/", views_supplies.supply_detail, name="supply_detail"),
    path("supplies/<int:pk>/items/add/", views_supplies.supply_item_add, name="supply_item_add"),
    path("supplies/<int:pk>/items/<int:item_id>/delete/", views_supplies.supply_item_delete, name="supply_item_delete"),
    path("supplies/<int:pk>/delete/", views_supplies.supply_delete, name="supply_delete"),

    path("views/", views_presentations.views_hub, name="views_hub"),
    path("views/books/", views_presentations.view_books, name="view_books"),
    path("views/publishers/", views_presentations.view_publishers, name="view_publishers"),
    path("views/clients/", views_presentations.view_active_clients, name="view_active_clients"),

    path("view-input/", views_presentations.view_input_hub, name="view_input_hub"),
    path("view-input/clients-local/", views_presentations.clients_local, name="clients_local"),
    path("view-input/clients-cascaded/", views_presentations.clients_cascaded, name="clients_cascaded"),
    path("view-input/books-genres/", views_presentations.books_genres, name="view_books_genres"),
    path("view-input/books-genres/<int:pk>/edit/", views_presentations.books_genres_edit, name="view_books_genres_edit"),
    path("view-input/books-genres/<int:pk>/delete/", views_presentations.books_genres_delete, name="view_books_genres_delete"),

    path("reports/", views_reports.reports, name="reports"),
    path("reports/materialized/refresh/", views_reports.refresh_materialized, name="refresh_materialized"),

    path("search/", views_search.search, name="search"),
    path("attack-demo/", views_security.attack_demo, name="attack_demo"),
    path("attack-demo/toggle/", views_security.attack_demo_toggle, name="attack_demo_toggle"),
    path("sql-log/", views_sqllog.sql_log, name="sql_log"),
    path("sql-log/clear/", views_sqllog.sql_log_clear, name="sql_log_clear"),

    path("lookup/clients/", views_lookup.lookup_clients, name="lookup_clients"),
    path("lookup/books/", views_lookup.lookup_books, name="lookup_books"),

    path("buyer/login/", views_auth.login_view, name="buyer_login"),
    path("buyer/register/", views_buyer.buyer_register, name="buyer_register"),
    path("buyer/logout/", views_buyer.buyer_logout, name="buyer_logout"),
    path("buyer/", views_buyer.buyer_account, name="buyer_account"),
    path("buyer/edit/", views_buyer.buyer_edit, name="buyer_edit"),
    path("books/<int:pk>/", views_buyer.book_detail, name="book_detail"),
    path("books/<int:pk>/review/", views_buyer.review_add, name="review_add"),

    path("promotions/", views_promotions.promotions_index, name="promotions"),
    path("promotions/<int:pk>/", views_promotions.promotion_detail, name="promotion_detail"),

    path("cart/", views_cart.cart_view, name="cart"),
    path("cart/add/", views_cart.cart_add, name="cart_add"),
    path("cart/update/", views_cart.cart_update, name="cart_update"),
    path("cart/remove/", views_cart.cart_remove, name="cart_remove"),
    path("cart/clear/", views_cart.cart_clear, name="cart_clear"),
    path("cart/checkout/", views_cart.cart_checkout, name="cart_checkout"),
]
