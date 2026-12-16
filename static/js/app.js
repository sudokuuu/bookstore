(function () {
    "use strict";

    document.addEventListener("DOMContentLoaded", function () {
        initAutocomplete();
        initValidationMessages();
        initCartRemoveModal();
        initAttackExample();
    });

    function initAttackExample() {
        var button = document.getElementById("insert-attack");
        if (!button) {
            return;
        }
        button.addEventListener("click", function () {
            var input = document.getElementById("q");
            if (!input) {
                return;
            }
            input.value = button.dataset.payload || "";
            input.focus();
        });
    }

    function initCartRemoveModal() {
        var modal = document.getElementById("remove-modal");
        if (!modal) {
            return;
        }
        var textEl = document.getElementById("remove-modal-text");
        var bookInput = document.getElementById("remove-modal-book-id");
        var modeInput = document.getElementById("remove-modal-mode");
        var oneBtn = document.getElementById("remove-modal-one");
        var allBtn = document.getElementById("remove-modal-all");
        var cancelBtn = document.getElementById("remove-modal-cancel");

        document.querySelectorAll(".js-remove-item").forEach(function (button) {
            button.addEventListener("click", function () {
                var title = button.dataset.title || "";
                var quantity = parseInt(button.dataset.quantity, 10) || 0;
                bookInput.value = button.dataset.bookId || "";
                modeInput.value = "all";
                if (quantity > 1) {
                    textEl.textContent = "Вы уверены, что хотите удалить книгу «" + title +
                        "» из корзины? Укажите, что удалить: одну штуку или всю строку (" +
                        quantity + " шт.).";
                    oneBtn.style.display = "inline-flex";
                    oneBtn.textContent = "Удалить 1 штуку";
                    allBtn.textContent = "Удалить всю строку (" + quantity + " шт.)";
                } else {
                    textEl.textContent = "Вы уверены, что хотите удалить книгу «" + title +
                        "» из корзины?";
                    oneBtn.style.display = "none";
                    allBtn.textContent = "Удалить";
                }
                modal.hidden = false;
                cancelBtn.focus();
            });
        });

        oneBtn.addEventListener("click", function () {
            modeInput.value = "one";
        });
        allBtn.addEventListener("click", function () {
            modeInput.value = "all";
        });
        cancelBtn.addEventListener("click", function () {
            modal.hidden = true;
        });
        modal.addEventListener("click", function (event) {
            if (event.target === modal) {
                modal.hidden = true;
            }
        });
        document.addEventListener("keydown", function (event) {
            if (event.key === "Escape" && !modal.hidden) {
                modal.hidden = true;
            }
        });
    }

    function initValidationMessages() {
        var fields = document.querySelectorAll("input, textarea, select");
        fields.forEach(function (field) {
            if (!field.willValidate) {
                return;
            }
            field.addEventListener("invalid", function () {
                var validity = field.validity;
                if (validity.valueMissing) {
                    if (field.tagName === "SELECT") {
                        field.setCustomValidity("Выберите значение из списка.");
                    } else {
                        field.setCustomValidity("Заполните это поле.");
                    }
                } else if (validity.typeMismatch) {
                    if (field.type === "email") {
                        field.setCustomValidity("Введите корректный адрес электронной почты.");
                    } else {
                        field.setCustomValidity("Введите корректное значение.");
                    }
                } else if (validity.badInput) {
                    field.setCustomValidity("Введите корректное значение.");
                } else if (validity.rangeUnderflow) {
                    field.setCustomValidity("Значение слишком маленькое.");
                } else if (validity.rangeOverflow) {
                    field.setCustomValidity("Значение слишком большое.");
                } else if (validity.stepMismatch) {
                    field.setCustomValidity("Введите корректное числовое значение.");
                } else if (validity.tooShort) {
                    field.setCustomValidity("Значение слишком короткое.");
                } else if (validity.tooLong) {
                    field.setCustomValidity("Значение слишком длинное.");
                } else if (validity.patternMismatch) {
                    field.setCustomValidity("Значение указано неверно.");
                } else {
                    field.setCustomValidity("");
                }
            });
            field.addEventListener("input", function () {
                field.setCustomValidity("");
            });
            field.addEventListener("change", function () {
                field.setCustomValidity("");
            });
        });
    }

    function initAutocomplete() {
        document.querySelectorAll(".autocomplete").forEach(function (root) {
            var input = root.querySelector(".autocomplete-input");
            var hidden = root.querySelector(".autocomplete-value");
            var list = root.querySelector(".autocomplete-list");
            var url = root.dataset.url;
            var fillPriceId = root.dataset.fillPrice || "";
            var timer = null;
            var items = [];
            var form = root.closest("form");

            if (!input || !hidden || !list || !url) {
                return;
            }

            function hideList() {
                list.classList.remove("open");
                list.innerHTML = "";
            }

            function selectItem(item) {
                input.value = item.label;
                hidden.value = item.id;
                input.setCustomValidity("");
                hideList();
                if (fillPriceId && item.price) {
                    var priceInput = document.getElementById(fillPriceId);
                    if (priceInput && !priceInput.value) {
                        var number = Number(item.price);
                        priceInput.value = isNaN(number) ? item.price : number.toFixed(2);
                    }
                }
            }

            function renderList() {
                list.innerHTML = "";
                if (!items.length) {
                    hideList();
                    return;
                }
                items.forEach(function (item) {
                    var li = document.createElement("li");
                    li.textContent = item.label;
                    li.addEventListener("mousedown", function (event) {
                        event.preventDefault();
                        selectItem(item);
                    });
                    list.appendChild(li);
                });
                list.classList.add("open");
            }

            input.addEventListener("input", function () {
                hidden.value = "";
                var query = input.value.trim();
                if (timer) {
                    clearTimeout(timer);
                }
                if (!query) {
                    items = [];
                    hideList();
                    return;
                }
                timer = setTimeout(function () {
                    fetch(url + "?q=" + encodeURIComponent(query), {
                        headers: { "Accept": "application/json" }
                    })
                        .then(function (response) {
                            if (!response.ok) {
                                return [];
                            }
                            return response.json();
                        })
                        .then(function (data) {
                            items = Array.isArray(data) ? data : [];
                            renderList();
                        })
                        .catch(function () {
                            items = [];
                            hideList();
                        });
                }, 200);
            });

            input.addEventListener("blur", function () {
                setTimeout(hideList, 150);
            });

            if (form) {
                form.addEventListener("submit", function (event) {
                    if (!hidden.value) {
                        input.setCustomValidity("Выберите значение из списка подсказок.");
                        input.reportValidity();
                        event.preventDefault();
                    } else {
                        input.setCustomValidity("");
                    }
                });
            }
        });
    }
})();
