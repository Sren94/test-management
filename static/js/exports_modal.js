(function () {
  "use strict";

  const openButton = document.getElementById("ex-open");
  const modal = document.getElementById("ex-modal");
  if (!openButton || !modal) return;

  function openModal() {
    if (typeof modal.showModal === "function") {
      modal.showModal();
    } else {
      modal.setAttribute("open", "");
    }
  }

  function closeModal() {
    if (typeof modal.close === "function") {
      modal.close();
    } else {
      modal.removeAttribute("open");
    }
    openButton.focus();
  }

  openButton.addEventListener("click", openModal);

  modal.addEventListener("click", function (event) {
    // click on the backdrop (the dialog itself) or on any close control
    if (event.target === modal || event.target.closest("[data-ex-close]")) {
      closeModal();
    }
  });
})();