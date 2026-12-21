(() => {
  // 1. Mobile Navigation Drawer
  const menuToggle = document.querySelector(".menu-toggle");
  const mobileMenu = document.getElementById("mobile-menu");

  if (menuToggle && mobileMenu) {
    menuToggle.addEventListener("click", () => {
      const expanded = menuToggle.getAttribute("aria-expanded") === "true";
      menuToggle.setAttribute("aria-expanded", String(!expanded));
      mobileMenu.hidden = expanded;
    });

    mobileMenu.querySelectorAll("a").forEach((link) => {
      link.addEventListener("click", () => {
        menuToggle.setAttribute("aria-expanded", "false");
        mobileMenu.hidden = true;
      });
    });
  }

  // 2. Hero Interactive Scanner Demo
  const sampleData = {
    oreo: {
      safe: true,
      alertText: "No tracked allergens detected (Tree Nuts, Shellfish clear)",
      foodName: "Oreo Cookies (3 pcs)",
      sugarVal: "14g",
      budgetLabel: "14g / 50g (28%)",
      meterPct: 28,
      meterColor: "#1B5E3A",
      portionText:
        "To stay sharp for volleyball practice without a mid-session sugar crash, limit to 2 cookies (9g sugar), leaving 41g remaining today.",
    },
    padthai: {
      safe: false,
      alertText: "Allergen Warning: Contains Shellfish (Shrimp) & possible Tree Nuts",
      foodName: "Shrimp Pad Thai",
      sugarVal: "18g",
      budgetLabel: "18g / 50g (36%)",
      meterPct: 36,
      meterColor: "#B91C1C",
      portionText:
        "Do not consume as prepared. Show your Medical Chef Card and request a shellfish-free, nut-free chicken rice noodle dish instead.",
    },
    yogurt: {
      safe: true,
      alertText: "Safe: Clear of Tree Nuts & Shellfish. Great post-game recovery.",
      foodName: "Greek Yogurt & Berry Oat Bowl",
      sugarVal: "9g",
      budgetLabel: "9g / 50g (18%)",
      meterPct: 18,
      meterColor: "#1B5E3A",
      portionText:
        "Strong match for volleyball recovery—1 full bowl delivers 18g protein with only 9g sugar, leaving 41g in your daily allowance.",
    },
  };

  const safeIconSvg =
    '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" /><polyline points="22 4 12 14.01 9 11.01" /></svg>';
  const dangerIconSvg =
    '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z" /><line x1="12" y1="9" x2="12" y2="13" /><line x1="12" y1="17" x2="12.01" y2="17" /></svg>';

  const sampleButtons = document.querySelectorAll(".sample-chip");
  const alertBox = document.getElementById("preview-alert-box");
  const alertIcon = document.getElementById("preview-alert-icon");
  const alertText = document.getElementById("preview-alert-text");
  const foodName = document.getElementById("preview-food-name");
  const sugarVal = document.getElementById("preview-sugar-val");
  const budgetLabel = document.getElementById("preview-budget-label");
  const meterFill = document.getElementById("preview-meter-fill");
  const portionBox = document.getElementById("preview-portion-box");
  const portionLabel = document.getElementById("preview-portion-label");
  const portionText = document.getElementById("preview-portion-text");

  sampleButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const key = btn.getAttribute("data-sample");
      const item = sampleData[key];
      if (!item) return;

      sampleButtons.forEach((b) => b.classList.remove("is-active"));
      btn.classList.add("is-active");

      alertBox.className = `preview-alert ${
        item.safe ? "preview-alert--safe" : "preview-alert--danger"
      }`;
      alertIcon.innerHTML = item.safe ? safeIconSvg : dangerIconSvg;
      alertText.textContent = item.alertText;
      foodName.textContent = item.foodName;
      sugarVal.textContent = item.sugarVal;
      budgetLabel.textContent = item.budgetLabel;
      meterFill.style.width = `${item.meterPct}%`;
      meterFill.style.backgroundColor = item.meterColor;
      portionBox.classList.toggle("preview-portion--danger", !item.safe);
      portionLabel.textContent = item.safe ? "Safe Performance Portion" : "Safety Guidance";
      portionText.textContent = item.portionText;
    });
  });

  // 3. Interactive How-It-Works Tabs (with keyboard navigation)
  const tabs = Array.from(document.querySelectorAll(".showcase-tab"));
  const panels = Array.from(document.querySelectorAll(".stage-panel"));

  function activateTab(index) {
    tabs.forEach((tab, i) => {
      const isSelected = i === index;
      tab.classList.toggle("is-active", isSelected);
      tab.setAttribute("aria-selected", String(isSelected));
    });
    panels.forEach((panel, i) => {
      const isSelected = i === index;
      panel.classList.toggle("is-active", isSelected);
      panel.hidden = !isSelected;
    });
  }

  tabs.forEach((tab, index) => {
    tab.addEventListener("click", () => activateTab(index));
    tab.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" || e.key === "ArrowRight") {
        e.preventDefault();
        const next = (index + 1) % tabs.length;
        activateTab(next);
        tabs[next].focus();
      } else if (e.key === "ArrowUp" || e.key === "ArrowLeft") {
        e.preventDefault();
        const prev = (index - 1 + tabs.length) % tabs.length;
        activateTab(prev);
        tabs[prev].focus();
      }
    });
  });

  // 4. Pricing Monthly / Annual Toggle
  const billingBtns = document.querySelectorAll(".billing-btn");
  const proPrice = document.getElementById("pro-price");
  const proPeriod = document.getElementById("pro-period");

  billingBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const mode = btn.getAttribute("data-billing");
      billingBtns.forEach((b) => b.classList.remove("is-active"));
      btn.classList.add("is-active");

      if (mode === "annual") {
        proPrice.textContent = "$7";
        proPeriod.textContent = "/ month (billed $84/yr)";
      } else {
        proPrice.textContent = "$9";
        proPeriod.textContent = "/ month";
      }
    });
  });
})();
