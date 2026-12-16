from datetime import date

from django import forms

from catalog.services import normalize_phone_e164


class StyledForm(forms.Form):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            existing = widget.attrs.get("class", "")
            if isinstance(widget, forms.CheckboxInput):
                css = "checkbox"
            elif isinstance(widget, forms.SelectMultiple):
                css = "input select-multiple"
            elif isinstance(widget, (forms.Select, forms.DateInput)):
                css = "input"
                if isinstance(widget, forms.DateInput):
                    widget.input_type = "date"
            else:
                css = "input"
            widget.attrs["class"] = (existing + " " + css).strip()


class BuyerLoginForm(StyledForm):
    login = forms.CharField(
        label="Электронная почта или телефон",
        max_length=100,
        error_messages={"required": "Укажите электронную почту или телефон."},
        widget=forms.TextInput(attrs={"placeholder": "Электронная почта или телефон"}),
    )
    password = forms.CharField(
        label="Пароль",
        widget=forms.PasswordInput,
        error_messages={"required": "Укажите пароль."},
    )


class BuyerRegistrationForm(StyledForm):
    full_name = forms.CharField(
        label="Полное имя",
        max_length=150,
        error_messages={"required": "Укажите полное имя."},
    )
    phone = forms.CharField(
        label="Телефон",
        max_length=30,
        error_messages={"required": "Укажите телефон."},
        widget=forms.TextInput(attrs={"placeholder": "+7 900 000-00-00"}),
    )
    email = forms.EmailField(
        label="Электронная почта",
        max_length=100,
        error_messages={
            "required": "Укажите электронную почту.",
            "invalid": "Введите корректный адрес электронной почты.",
        },
        widget=forms.EmailInput(attrs={"placeholder": "Укажите вашу электронную почту"}),
    )
    password = forms.CharField(
        label="Пароль",
        min_length=6,
        widget=forms.PasswordInput,
        help_text="Не меньше 6 символов. Рекомендуем использовать буквы и цифры и не брать простые сочетания вроде 123456.",
        error_messages={
            "required": "Придумайте пароль.",
            "min_length": "Пароль должен содержать не меньше 6 символов.",
        },
    )
    password_confirm = forms.CharField(
        label="Повтор пароля",
        widget=forms.PasswordInput,
        error_messages={"required": "Повторите пароль."},
    )
    password_confirm = forms.CharField(
        label="Повтор пароля",
        widget=forms.PasswordInput,
        error_messages={"required": "Повторите пароль."},
    )

    def clean_phone(self):
        raw = self.cleaned_data.get("phone", "")
        normalized = normalize_phone_e164(raw)
        if not normalized:
            raise forms.ValidationError("Укажите телефон в формате +7XXXXXXXXXX или 8XXXXXXXXXX.")
        return normalized

    def clean(self):
        data = super().clean()
        password = data.get("password")
        confirm = data.get("password_confirm")
        if password and confirm and password != confirm:
            self.add_error("password_confirm", "Пароли не совпадают.")
        return data


class BuyerProfileForm(StyledForm):
    full_name = forms.CharField(
        label="Полное имя",
        max_length=150,
        error_messages={"required": "Укажите полное имя."},
    )
    phone = forms.CharField(
        label="Телефон",
        max_length=30,
        error_messages={"required": "Укажите телефон."},
        widget=forms.TextInput(attrs={"placeholder": "+7 900 000-00-00"}),
    )
    email = forms.EmailField(
        label="Электронная почта",
        max_length=100,
        error_messages={
            "required": "Укажите электронную почту.",
            "invalid": "Введите корректный адрес электронной почты.",
        },
    )

    def clean_phone(self):
        raw = self.cleaned_data.get("phone", "")
        normalized = normalize_phone_e164(raw)
        if not normalized:
            raise forms.ValidationError("Укажите телефон в формате +7XXXXXXXXXX или 8XXXXXXXXXX.")
        return normalized


class BuyerPasswordForm(StyledForm):
    current_password = forms.CharField(
        label="Текущий пароль",
        widget=forms.PasswordInput,
        error_messages={"required": "Укажите текущий пароль."},
    )
    new_password = forms.CharField(
        label="Новый пароль",
        min_length=6,
        widget=forms.PasswordInput,
        help_text="Не меньше 6 символов. Рекомендуем использовать буквы и цифры и не брать простые сочетания вроде 123456.",
        error_messages={
            "required": "Придумайте новый пароль.",
            "min_length": "Пароль должен содержать не меньше 6 символов.",
        },
    )
    new_password_confirm = forms.CharField(
        label="Повтор нового пароля",
        widget=forms.PasswordInput,
        error_messages={"required": "Повторите новый пароль."},
    )

    def clean(self):
        data = super().clean()
        password = data.get("new_password")
        confirm = data.get("new_password_confirm")
        if password and confirm and password != confirm:
            self.add_error("new_password_confirm", "Пароли не совпадают.")
        return data


class AuthorForm(StyledForm):
    full_name = forms.CharField(
        label="Полное имя",
        max_length=150,
        error_messages={"required": "Укажите полное имя автора."},
    )
    country = forms.CharField(label="Страна", max_length=100, required=False)


class GenreForm(StyledForm):
    name = forms.CharField(
        label="Название жанра",
        max_length=100,
        error_messages={"required": "Укажите название жанра."},
    )
    description = forms.CharField(
        label="Описание",
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )


class PublisherForm(StyledForm):
    name = forms.CharField(
        label="Название издательства",
        max_length=150,
        error_messages={"required": "Укажите название издательства."},
    )
    city = forms.CharField(label="Город", max_length=100, required=False)


class LanguageForm(StyledForm):
    name = forms.CharField(
        label="Название языка",
        max_length=50,
        error_messages={"required": "Укажите название языка."},
    )


class SupplierForm(StyledForm):
    name = forms.CharField(
        label="Название поставщика",
        max_length=150,
        error_messages={"required": "Укажите название поставщика."},
    )
    phone = forms.CharField(label="Телефон", max_length=20, required=False)
    address = forms.CharField(
        label="Адрес",
        required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
    )


class PromotionForm(StyledForm):
    name = forms.CharField(
        label="Название акции",
        max_length=150,
        error_messages={"required": "Укажите название акции."},
    )
    discount_percent = forms.IntegerField(
        label="Скидка, %",
        min_value=0,
        max_value=100,
        required=False,
    )
    start_date = forms.DateField(
        label="Дата начала",
        required=False,
        widget=forms.DateInput(format="%Y-%m-%d"),
    )
    end_date = forms.DateField(
        label="Дата окончания",
        required=False,
        widget=forms.DateInput(format="%Y-%m-%d"),
    )
    terms = forms.CharField(
        label="Условия акции",
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def clean(self):
        data = super().clean()
        start = data.get("start_date")
        end = data.get("end_date")
        if start and end and end < start:
            self.add_error("end_date", "Дата окончания не может быть раньше даты начала.")
        return data


class ClientForm(StyledForm):
    full_name = forms.CharField(
        label="Полное имя",
        max_length=150,
        error_messages={"required": "Укажите полное имя клиента."},
    )
    phone = forms.CharField(label="Телефон", max_length=20, required=False)
    email = forms.EmailField(
        label="Электронная почта",
        max_length=100,
        required=False,
        error_messages={"invalid": "Введите корректный адрес электронной почты."},
    )
    personal_discount_percent = forms.IntegerField(
        label="Персональная скидка, %",
        min_value=0,
        max_value=100,
        initial=0,
        required=False,
    )

    def clean_phone(self):
        raw = (self.cleaned_data.get("phone") or "").strip()
        if not raw:
            return ""
        normalized = normalize_phone_e164(raw)
        if not normalized:
            raise forms.ValidationError("Укажите телефон в формате +7XXXXXXXXXX или 8XXXXXXXXXX.")
        return normalized

    def clean_personal_discount_percent(self):
        value = self.cleaned_data.get("personal_discount_percent")
        return 0 if value is None else value


class BookForm(StyledForm):
    title = forms.CharField(
        label="Название книги",
        max_length=200,
        error_messages={"required": "Укажите название книги."},
    )
    publisher_id = forms.ChoiceField(label="Издательство", required=False)
    language_id = forms.ChoiceField(label="Язык", required=False)
    price = forms.DecimalField(
        label="Цена, ₽",
        max_digits=10,
        decimal_places=2,
        min_value=0.01,
        error_messages={"required": "Укажите цену книги."},
    )
    publication_year = forms.IntegerField(
        label="Год издания",
        min_value=1000,
        max_value=2100,
        required=False,
    )
    page_count = forms.IntegerField(
        label="Количество страниц",
        min_value=1,
        required=False,
    )
    stock_quantity = forms.IntegerField(
        label="Остаток на складе",
        min_value=0,
        required=False,
    )
    authors = forms.MultipleChoiceField(
        label="Авторы",
        required=False,
        widget=forms.SelectMultiple(attrs={"size": 8}),
        help_text="Можно выбрать одного или нескольких авторов.",
    )
    genres = forms.MultipleChoiceField(
        label="Жанры",
        required=False,
        widget=forms.SelectMultiple(attrs={"size": 8}),
    )
    promotions = forms.MultipleChoiceField(
        label="Акции",
        required=False,
        widget=forms.SelectMultiple(attrs={"size": 6}),
    )

    def __init__(self, *args, choices=None, **kwargs):
        super().__init__(*args, **kwargs)
        choices = choices or {}
        self.fields["publisher_id"].choices = [("", "Не выбрано")] + choices.get("publishers", [])
        self.fields["language_id"].choices = [("", "Не выбрано")] + choices.get("languages", [])
        self.fields["authors"].choices = choices.get("authors", [])
        self.fields["genres"].choices = choices.get("genres", [])
        self.fields["promotions"].choices = choices.get("promotions", [])

    def clean_stock_quantity(self):
        value = self.cleaned_data.get("stock_quantity")
        return 0 if value is None else value


class BookGenreForm(StyledForm):
    title = forms.CharField(
        label="Название книги",
        max_length=200,
        error_messages={"required": "Укажите название книги."},
    )
    genre_name = forms.CharField(
        label="Жанр",
        max_length=100,
        error_messages={"required": "Укажите жанр."},
    )
    price = forms.DecimalField(
        label="Цена, ₽",
        max_digits=10,
        decimal_places=2,
        min_value=0.01,
        error_messages={"required": "Укажите цену книги."},
    )
    publication_year = forms.IntegerField(
        label="Год издания",
        min_value=1000,
        max_value=2100,
        required=False,
    )


class BookGenreEditForm(StyledForm):
    title = forms.CharField(
        label="Название книги",
        max_length=200,
        error_messages={"required": "Укажите название книги."},
    )
    genre_name = forms.CharField(
        label="Жанр",
        max_length=100,
        error_messages={"required": "Укажите жанр."},
    )


class ClientViewForm(StyledForm):
    full_name = forms.CharField(
        label="Полное имя",
        max_length=150,
        error_messages={"required": "Укажите полное имя клиента."},
    )
    email = forms.EmailField(
        label="Электронная почта",
        max_length=100,
        required=False,
        error_messages={"invalid": "Введите корректный адрес электронной почты."},
    )
    personal_discount_percent = forms.IntegerField(
        label="Персональная скидка, %",
        min_value=0,
        max_value=100,
        initial=10,
        error_messages={"required": "Укажите размер скидки."},
    )


class SaleCreateForm(StyledForm):
    client_id = forms.CharField(widget=forms.HiddenInput(), required=True)
    client_label = forms.CharField(
        label="Клиент",
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Начните вводить имя клиента или его код"}),
    )
    sale_date = forms.DateField(
        label="Дата продажи",
        initial=date.today,
        widget=forms.DateInput(format="%Y-%m-%d"),
        error_messages={"required": "Укажите дату продажи."},
    )

    def clean_client_id(self):
        value = (self.cleaned_data.get("client_id") or "").strip()
        if not value:
            raise forms.ValidationError("Выберите клиента из списка подсказок.")
        try:
            number = int(value)
        except ValueError:
            raise forms.ValidationError("Выберите клиента из списка подсказок.")
        if number <= 0:
            raise forms.ValidationError("Выберите клиента из списка подсказок.")
        return number


class SaleItemForm(StyledForm):
    book_id = forms.CharField(widget=forms.HiddenInput(), required=True)
    book_label = forms.CharField(
        label="Книга",
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Начните вводить название книги или её код"}),
    )
    quantity = forms.IntegerField(
        label="Количество",
        min_value=1,
        initial=1,
        error_messages={"required": "Укажите количество."},
    )
    sale_price = forms.DecimalField(
        label="Цена продажи, ₽",
        max_digits=10,
        decimal_places=2,
        min_value=0.01,
        required=False,
        help_text="Если оставить поле пустым, будет подставлена цена книги.",
    )
    is_discounted = forms.BooleanField(label="Применена скидка", required=False)

    def clean_book_id(self):
        value = (self.cleaned_data.get("book_id") or "").strip()
        if not value:
            raise forms.ValidationError("Выберите книгу из списка подсказок.")
        try:
            number = int(value)
        except ValueError:
            raise forms.ValidationError("Выберите книгу из списка подсказок.")
        if number <= 0:
            raise forms.ValidationError("Выберите книгу из списка подсказок.")
        return number


class SupplyCreateForm(StyledForm):
    supplier_id = forms.ChoiceField(
        label="Поставщик",
        error_messages={"required": "Выберите поставщика."},
    )
    supply_date = forms.DateField(
        label="Дата поставки",
        initial=date.today,
        widget=forms.DateInput(format="%Y-%m-%d"),
        error_messages={"required": "Укажите дату поставки."},
    )

    def __init__(self, *args, choices=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["supplier_id"].choices = [("", "Выберите поставщика")] + (choices or [])


class SupplyItemForm(StyledForm):
    book_id = forms.CharField(widget=forms.HiddenInput(), required=True)
    book_label = forms.CharField(
        label="Книга",
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Начните вводить название книги или её код"}),
    )
    quantity = forms.IntegerField(
        label="Количество",
        min_value=1,
        initial=1,
        error_messages={"required": "Укажите количество."},
    )
    purchase_price = forms.DecimalField(
        label="Закупочная цена, ₽",
        max_digits=10,
        decimal_places=2,
        min_value=0.01,
        error_messages={"required": "Укажите закупочную цену."},
    )

    def clean_book_id(self):
        value = (self.cleaned_data.get("book_id") or "").strip()
        if not value:
            raise forms.ValidationError("Выберите книгу из списка подсказок.")
        try:
            number = int(value)
        except ValueError:
            raise forms.ValidationError("Выберите книгу из списка подсказок.")
        if number <= 0:
            raise forms.ValidationError("Выберите книгу из списка подсказок.")
        return number
