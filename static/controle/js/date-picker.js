(() => {
    if (typeof flatpickr === "undefined") return;

    flatpickr.localize(flatpickr.l10ns.pt);

    document.querySelectorAll(".js-date-picker").forEach((field) => {
        const options = {
            dateFormat: "Y-m-d",
            altInput: true,
            altFormat: "d/m/Y",
            allowInput: true,
            disableMobile: true,
            locale: "pt",
        };

        if (field.name === "data") {
            options.maxDate = "today";
        }

        flatpickr(field, options);
    });
})();
