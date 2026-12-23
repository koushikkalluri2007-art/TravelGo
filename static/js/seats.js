document.addEventListener("DOMContentLoaded", () => {
  const seatGrid = document.getElementById("seat-grid");
  if (!seatGrid) return;

  const pricePerSeat = Number(seatGrid.dataset.price || 0);
  const maxSeats = Number(seatGrid.dataset.maxSeats || 6);
  const currency = seatGrid.dataset.currency || "₹";

  const selectedLabel = document.getElementById("selected-seats-label");
  const totalLabel = document.getElementById("total-fare-label");
  const seatsInput = document.getElementById("selected-seats-input");
  const confirmBtn = document.getElementById("confirm-seats-btn");
  const warningEl = document.getElementById("seat-warning");

  const selected = new Set();

  const updateSummary = () => {
    const sorted = Array.from(selected).sort();
    selectedLabel.textContent = sorted.length ? sorted.join(", ") : "None";
    const total = sorted.length * pricePerSeat;
    totalLabel.textContent = `${currency}${total.toLocaleString("en-IN")}`;
    seatsInput.value = sorted.join(",");
    confirmBtn.disabled = sorted.length === 0;
  };

  const showWarning = (msg) => {
    if (!warningEl) return;
    warningEl.textContent = msg;
    warningEl.hidden = !msg;
  };

  seatGrid.querySelectorAll(".seat.available").forEach((btn) => {
    btn.addEventListener("click", () => {
      const code = btn.dataset.seat;
      if (selected.has(code)) {
        selected.delete(code);
        btn.classList.remove("selected");
        showWarning("");
      } else {
        if (selected.size >= maxSeats) {
          showWarning(`You can select up to ${maxSeats} seats per booking.`);
          return;
        }
        selected.add(code);
        btn.classList.add("selected");
        showWarning("");
      }
      updateSummary();
    });
  });

  updateSummary();
});
