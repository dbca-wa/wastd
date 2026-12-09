document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll(".egg-datetime").forEach(function (input) {
        input.addEventListener("input", function () {
            const digits = this.value.replace(/\D/g, "").slice(0, 12);

            let formatted = digits.slice(0, 2);

            if (digits.length > 2) {
                formatted += "/" + digits.slice(2, 4);
            }
            if (digits.length > 4) {
                formatted += "/" + digits.slice(4, 8);
            }
            if (digits.length > 8) {
                formatted += " " + digits.slice(8, 10);
            }
            if (digits.length > 10) {
                formatted += ":" + digits.slice(10, 12);
            }

            this.value = formatted;
        });
    });
    document.querySelectorAll(".egg-datasheet").forEach(function (section) {

        const tableBody = section.querySelector(".egg-measurements-body");
        const addButton = section.querySelector(".add-egg-measurement");

        if (!tableBody || !addButton) {
            return;
        }

        function renumberEggs() {
            tableBody.querySelectorAll("tr").forEach(function (row, index) {
                row.querySelector(".egg-number").textContent = index + 1;
            });
        }

        addButton.addEventListener("click", function () {

            const row = document.createElement("tr");

            row.innerHTML = `
                <td class="egg-number"></td>

                <td>
                    <input type="number"
                           step="0.01"
                           min="0"
                           class="form-control">
                </td>

                <td>
                    <input type="number"
                           step="0.01"
                           min="0"
                           class="form-control">
                </td>

                <td>
                    <input type="number"
                           step="0.01"
                           min="0"
                           class="form-control">
                </td>

                <td>
                    <button type="button"
                            class="btn btn-danger btn-sm remove-egg">
                        Remove
                    </button>
                </td>
            `;

            tableBody.appendChild(row);

            renumberEggs();
        });

        tableBody.addEventListener("click", function (event) {

            const removeButton = event.target.closest(".remove-egg");

            if (!removeButton || !tableBody.contains(removeButton)) {
                return;
            }

            removeButton.closest("tr").remove();

            renumberEggs();
        });

    });

});