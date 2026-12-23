document.addEventListener("DOMContentLoaded", () => {
  // Home page tabbed search switcher
  const modeTabs = document.querySelectorAll(".mode-tab");
  const modeInput = document.getElementById("search-mode-input");
  const transportFields = document.querySelector(".transport-fields");
  const hotelFields = document.querySelector(".hotel-fields");

  const setGroupDisabled = (container, disabled) => {
    if (!container) return;
    container.querySelectorAll("input, select, button").forEach((el) => {
      if (el.tagName !== "BUTTON") {
        el.disabled = disabled;
      }
    });
  };

  if (modeTabs.length && modeInput) {
    modeTabs.forEach((tab) => {
      tab.addEventListener("click", () => {
        const mode = tab.dataset.mode;
        modeTabs.forEach((t) => {
          t.classList.remove("active");
          t.setAttribute("aria-selected", "false");
        });
        tab.classList.add("active");
        tab.setAttribute("aria-selected", "true");
        modeInput.value = mode;

        if (mode === "hotel") {
          transportFields.classList.add("hidden");
          hotelFields.classList.remove("hidden");
          setGroupDisabled(transportFields, true);
          setGroupDisabled(hotelFields, false);
        } else {
          hotelFields.classList.add("hidden");
          transportFields.classList.remove("hidden");
          setGroupDisabled(hotelFields, true);
          setGroupDisabled(transportFields, false);
        }
      });
    });
  }

  // Dismiss flash messages
  document.querySelectorAll(".flash-close").forEach((btn) => {
    btn.addEventListener("click", () => {
      btn.closest(".flash")?.remove();
    });
  });

  // Hero tourist destination slideshow
  const heroSlides = document.querySelectorAll(".hero-slide");
  const slideDots = document.querySelectorAll(".slide-dot");
  const slideLabel = document.getElementById("slide-label");
  const slideSub = document.getElementById("slide-sub");
  const slideCaption = document.getElementById("slide-caption");
  const prevBtn = document.getElementById("slide-prev");
  const nextBtn = document.getElementById("slide-next");

  if (heroSlides.length > 1) {
    let currentSlide = 0;
    let slideTimer = null;
    const INTERVAL_MS = 5000;

    const showSlide = (index) => {
      const nextIndex = (index + heroSlides.length) % heroSlides.length;
      if (nextIndex === currentSlide && heroSlides[nextIndex].classList.contains("active")) {
        return;
      }

      heroSlides.forEach((slide, i) => {
        if (i === nextIndex) {
          // Restart Ken Burns motion smoothly on activation
          slide.classList.remove("active");
          void slide.offsetWidth;
          slide.classList.add("active");
        } else {
          slide.classList.remove("active");
        }
      });

      slideDots.forEach((dot, i) => {
        dot.classList.toggle("active", i === nextIndex);
      });

      const activeSlide = heroSlides[nextIndex];
      if (slideCaption && slideLabel && slideSub) {
        slideCaption.style.opacity = "0";
        window.setTimeout(() => {
          slideLabel.textContent = activeSlide.dataset.label || "";
          slideSub.textContent = activeSlide.dataset.sub || "";
          slideCaption.style.opacity = "1";
        }, 220);
      }

      currentSlide = nextIndex;
    };

    const startAutoSlide = () => {
      if (slideTimer) window.clearInterval(slideTimer);
      slideTimer = window.setInterval(() => showSlide(currentSlide + 1), INTERVAL_MS);
    };

    const goTo = (index) => {
      showSlide(index);
      startAutoSlide();
    };

    slideDots.forEach((dot) => {
      dot.addEventListener("click", () => goTo(Number(dot.dataset.index || 0)));
    });

    prevBtn?.addEventListener("click", () => goTo(currentSlide - 1));
    nextBtn?.addEventListener("click", () => goTo(currentSlide + 1));

    startAutoSlide();
  }

  // Cancel booking confirmation prompt
  document.querySelectorAll("form[data-confirm-cancel]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      const id = form.dataset.confirmCancel;
      if (!window.confirm(`Cancel booking ${id}? A cancellation email alert will be sent.`)) {
        event.preventDefault();
      }
    });
  });
});
