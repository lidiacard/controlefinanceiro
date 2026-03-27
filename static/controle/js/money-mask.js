(() => {
    const moneyInputs = document.querySelectorAll(".money-mask");

    function formatMoney(value) {
        const digits = (value || "").replace(/\D/g, "");
        const normalized = digits.padStart(3, "0");
        const cents = normalized.slice(-2);
        let integer = normalized.slice(0, -2).replace(/^0+/, "");
        if (!integer) {
            integer = "0";
        }
        integer = integer.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
        return `R$ ${integer},${cents}`;
    }

    moneyInputs.forEach((input) => {
        if (input.value && !input.value.includes("R$")) {
            input.value = formatMoney(input.value);
        }

        input.addEventListener("input", () => {
            input.value = formatMoney(input.value);
        });

        input.addEventListener("focus", () => {
            if (!input.value) {
                input.value = "R$ 0,00";
                input.setSelectionRange(input.value.length, input.value.length);
            }
        });
    });
})();
