function qs(selector, parent = document) {
  return parent.querySelector(selector);
}

function qsa(selector, parent = document) {
  return Array.from(parent.querySelectorAll(selector));
}

function formatToman(value) {
  const num = Number(value);
  if (!Number.isFinite(num)) return "—";
  return `${Math.trunc(num).toLocaleString("en-US")} تومان`;
}

let toastTimer = null;
function showToast(message) {
  const el = qs("#toast");
  if (!el) return;
  el.textContent = message;
  el.classList.add("is-visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.classList.remove("is-visible");
  }, 2200);
}

function getCsrfToken() {
  const meta = qs('meta[name="csrf-token"]');
  return meta ? meta.getAttribute("content") : "";
}

async function postCart(payload) {
  const res = await fetch("/cart", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRFToken": getCsrfToken() },
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => null);
  if (res.status === 401) {
    const err = new Error((data && data.message) || "برای ادامه وارد شوید.");
    err.code = "unauthorized";
    throw err;
  }
  if (!res.ok || !data || data.ok === false) {
    const msg = (data && data.message) || "خطا در انجام عملیات.";
    throw new Error(msg);
  }
  return data;
}

function setCartCount(count) {
  const el = qs("#cartCount");
  if (!el) return;
  el.textContent = String(count);
}

function initAddToCart() {
  qsa(".js-add-to-cart").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const variantId = btn.getAttribute("data-variant-id");
      if (!variantId) return;
      btn.disabled = true;
      try {
        const data = await postCart({ action: "add", variant_id: Number(variantId), quantity: 1 });
        setCartCount(data.cart_count || 0);
        showToast(data.message || "به سبد خرید اضافه شد.");
      } catch (e) {
        showToast(e.message);
        if (e.code === "unauthorized") {
          setTimeout(() => {
            window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
          }, 600);
        }
      } finally {
        btn.disabled = false;
      }
    });
  });
}

function initProductVariantAdd() {
  const select = qs("#variantSelect");
  const btn = qs("#addToCartVariantBtn");
  if (!select || !btn) return;

  function sync() {
    const opt = select.selectedOptions[0];
    const stock = Number(opt?.getAttribute("data-stock") || 0);
    btn.disabled = stock <= 0;
  }

  select.addEventListener("change", sync);
  sync();

  btn.addEventListener("click", async () => {
    const variantId = Number(select.value || 0);
    if (!variantId) return;
    btn.disabled = true;
    try {
      const data = await postCart({ action: "add", variant_id: variantId, quantity: 1 });
      setCartCount(data.cart_count || 0);
      showToast(data.message || "به سبد خرید اضافه شد.");
    } catch (e) {
      showToast(e.message);
      if (e.code === "unauthorized") window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
    } finally {
      sync();
    }
  });
}

function initCartControls() {
  const cartTotal = qs("#cartTotal");
  if (!cartTotal) return;
  const cartSubtotal = qs("#cartSubtotal");
  const cartDiscount = qs("#cartDiscount");
  const cartShipping = qs("#cartShipping");

  async function updateRow(variantId, quantity) {
    const row = qs(`[data-row-variant-id="${variantId}"]`);
    const input = qs(`#qty_${variantId}`);
    if (input) input.value = String(quantity);

    const data = await postCart({ action: "update", variant_id: Number(variantId), quantity: Number(quantity) });
    setCartCount(data.cart_count || 0);
    if (data.subtotal_text && cartSubtotal) cartSubtotal.textContent = data.subtotal_text;
    if (data.discount_text && cartDiscount) cartDiscount.textContent = data.discount_text;
    if (data.shipping_text && cartShipping) cartShipping.textContent = data.shipping_text;
    if (data.total_text && cartTotal) cartTotal.textContent = data.total_text;

    if (row) {
      const price = Number(row.getAttribute("data-price") || 0);
      const lineTotal = price * Number(quantity);
      const lineEl = qs(".js-line-total", row);
      if (lineEl) lineEl.textContent = formatToman(lineTotal);
    }
  }

  qsa(".js-qty-plus").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const variantId = btn.getAttribute("data-variant-id");
      const input = qs(`#qty_${variantId}`);
      const current = Number(input?.value || 0);
      const next = Math.max(1, current + 1);
      btn.disabled = true;
      try {
        await updateRow(variantId, next);
      } catch (e) {
        showToast(e.message);
        if (e.code === "unauthorized") window.location.href = `/login?next=${encodeURIComponent("/cart")}`;
      } finally {
        btn.disabled = false;
      }
    });
  });

  qsa(".js-qty-minus").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const variantId = btn.getAttribute("data-variant-id");
      const input = qs(`#qty_${variantId}`);
      const current = Number(input?.value || 0);
      const next = Math.max(0, current - 1);
      btn.disabled = true;
      try {
        await updateRow(variantId, next);
        if (next === 0) {
          const row = qs(`[data-row-variant-id="${variantId}"]`);
          row?.remove();
          if (qsa(".cart-row").length === 0) window.location.reload();
        }
      } catch (e) {
        showToast(e.message);
        if (e.code === "unauthorized") window.location.href = `/login?next=${encodeURIComponent("/cart")}`;
      } finally {
        btn.disabled = false;
      }
    });
  });

  qsa(".js-remove-item").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const variantId = btn.getAttribute("data-variant-id");
      btn.disabled = true;
      try {
        const data = await postCart({ action: "remove", variant_id: Number(variantId) });
        setCartCount(data.cart_count || 0);
        if (data.total_text && cartTotal) cartTotal.textContent = data.total_text;
        const row = qs(`[data-row-variant-id="${variantId}"]`);
        row?.remove();
        if (qsa(".cart-row").length === 0) window.location.reload();
        showToast("حذف شد.");
      } catch (e) {
        showToast(e.message);
        if (e.code === "unauthorized") window.location.href = `/login?next=${encodeURIComponent("/cart")}`;
      } finally {
        btn.disabled = false;
      }
    });
  });
}

function initTheme() {
  const key = "theme";
  const root = document.documentElement;
  const btn = qs("#themeToggle");

  function apply(theme) {
    if (theme === "light") root.setAttribute("data-theme", "light");
    else root.removeAttribute("data-theme");
    if (btn) {
      const icon = theme === "light" ? "fa-moon" : "fa-sun";
      btn.innerHTML = `<i class="fa-solid ${icon}"></i>`;
    }
  }

  const saved = localStorage.getItem(key);
  apply(saved === "light" ? "light" : "dark");

  if (btn) {
    btn.addEventListener("click", () => {
      const current = root.getAttribute("data-theme") === "light" ? "light" : "dark";
      const next = current === "light" ? "dark" : "light";
      if (next === "light") localStorage.setItem(key, "light");
      else localStorage.removeItem(key);
      apply(next);
    });
  }
}

function initSlider() {
  const slider = qs("[data-slider]");
  if (!slider) return;
  const slides = qsa(".slide", slider);
  const dotsWrap = qs("[data-slider-dots]", slider);
  if (slides.length <= 1 || !dotsWrap) return;

  let activeIndex = slides.findIndex((s) => s.classList.contains("is-active"));
  if (activeIndex < 0) activeIndex = 0;

  dotsWrap.innerHTML = "";
  const dots = slides.map((_, i) => {
    const dot = document.createElement("button");
    dot.type = "button";
    dot.className = `dot${i === activeIndex ? " is-active" : ""}`;
    dot.addEventListener("click", () => setActive(i));
    dotsWrap.appendChild(dot);
    return dot;
  });

  function setActive(i) {
    slides[activeIndex].classList.remove("is-active");
    dots[activeIndex].classList.remove("is-active");
    activeIndex = i;
    slides[activeIndex].classList.add("is-active");
    dots[activeIndex].classList.add("is-active");
  }

  setInterval(() => {
    const next = (activeIndex + 1) % slides.length;
    setActive(next);
  }, 4200);
}

function initClientValidation() {
  const forms = [qs("#contactForm"), qs("#checkoutForm")].filter(Boolean);
  forms.forEach((form) => {
    form.addEventListener("submit", (e) => {
      if (!form.checkValidity()) {
        e.preventDefault();
        showToast("لطفاً فیلدهای فرم را صحیح تکمیل کنید.");
      }
    });
  });
}

function initConfirmForms() {
  qsa("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (e) => {
      const msg = form.getAttribute("data-confirm") || "مطمئن هستید؟";
      if (!window.confirm(msg)) e.preventDefault();
    });
  });
}

function initAdminProductImageFields() {
  const urlInput = qs('input[name="image_url"]');
  const fileInput = qs('input[name="image_file"]');
  const storedInput = qs('input[name="stored_image_url"]');
  if (!urlInput || !fileInput) return;

  function normalize(v) {
    return String(v || "").trim();
  }

  function sync() {
    const urlVal = normalize(urlInput.value);
    const storedVal = storedInput ? normalize(storedInput.value) : "";
    const hasFile = Boolean(fileInput.files && fileInput.files.length > 0);

    if (urlVal) {
      fileInput.disabled = true;
      urlInput.disabled = false;
      return;
    }

    if (hasFile || storedVal) {
      urlInput.disabled = true;
      fileInput.disabled = false;
      return;
    }

    urlInput.disabled = false;
    fileInput.disabled = false;
  }

  urlInput.addEventListener("input", () => {
    if (normalize(urlInput.value)) fileInput.value = "";
    sync();
  });

  fileInput.addEventListener("change", () => {
    if (fileInput.files && fileInput.files.length > 0) urlInput.value = "";
    sync();
  });

  sync();
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();
  initAddToCart();
  initProductVariantAdd();
  initCartControls();
  initSlider();
  initClientValidation();
  initConfirmForms();
  initAdminProductImageFields();
});
