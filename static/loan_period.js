(function () {
    function setupForm(form) {
        var from = form.querySelector("input[name='date_from']");
        var until = form.querySelector("input[name='date_until']");
        if (!from || !until) return;

        function updateMinimum() {
            until.min = from.value;
            if (from.value && until.value && until.value < from.value) {
                until.value = "";
            }
        }

        from.addEventListener("input", updateMinimum);
        from.addEventListener("change", updateMinimum);
        updateMinimum();
    }

    document.querySelectorAll("form.loan-period-form").forEach(setupForm);
})();
