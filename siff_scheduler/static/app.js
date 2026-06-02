document.addEventListener("click", (event) => {
  const addButton = event.target.closest("[data-add-row]");
  if (addButton) {
    const table = document.querySelector("[data-wishlist]");
    const template = document.querySelector("#wishlist-row-template");
    if (table && template) {
      table.append(template.content.cloneNode(true));
      const rows = table.querySelectorAll(".wishlist-row");
      rows[rows.length - 1]?.querySelector("input")?.focus();
    }
  }

  const removeButton = event.target.closest("[data-remove-row]");
  if (removeButton) {
    const row = removeButton.closest(".wishlist-row");
    row?.remove();
  }
});

function resetTransportDefaults() {
  document.querySelectorAll("[data-default-transport]").forEach((form) => {
    const defaultValue = form.dataset.defaultTransport;
    form.querySelectorAll('input[name="transport_strategy"]').forEach((input) => {
      input.checked = input.value === defaultValue;
    });
  });
}

document.addEventListener("DOMContentLoaded", resetTransportDefaults);
window.addEventListener("pageshow", resetTransportDefaults);

document.addEventListener("submit", (event) => {
  const form = event.target.closest("[data-confirm-delete]");
  if (!form) {
    return;
  }
  const planName = form.dataset.confirmDelete;
  const input = form.querySelector('input[name="confirm_name"]');
  if (input?.value.trim() !== planName) {
    return;
  }
  const ok = window.confirm(`Delete plan "${planName}"? This cannot be undone.`);
  if (!ok) {
    event.preventDefault();
  }
});
