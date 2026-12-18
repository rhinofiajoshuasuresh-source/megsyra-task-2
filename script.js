document.addEventListener("DOMContentLoaded", function () {

    // Automatically hide notification messages
    const messages = document.querySelectorAll(".flash-message");

    messages.forEach(function (message) {
        setTimeout(function () {
            message.style.transition = "opacity 0.5s ease";
            message.style.opacity = "0";

            setTimeout(function () {
                message.remove();
            }, 500);

        }, 4000);
    });


    // Confirm before deleting assessment records
    const deleteForms = document.querySelectorAll(
        'form[action*="/delete/"]'
    );

    deleteForms.forEach(function (form) {
        form.addEventListener("submit", function (event) {

            const confirmed = confirm(
                "Are you sure you want to delete this assessment?"
            );

            if (!confirmed) {
                event.preventDefault();
            }

        });
    });


    // Button loading effect
    const buttons = document.querySelectorAll(
        'button[type="submit"]'
    );

    buttons.forEach(function (button) {

        button.addEventListener("click", function () {

            const form = button.closest("form");

            if (form && form.checkValidity()) {
                button.style.opacity = "0.8";
            }

        });

    });

});