// Verification page: copy an AI suggestion into the approve form when the verifier clicks "use".
document.addEventListener("click", function (e) {
  var b = e.target.closest(".ai-use");
  if (!b) return;
  var el = document.getElementById(b.dataset.field);
  if (!el) return;
  el.value = b.dataset.value;
  el.dispatchEvent(new Event("change", { bubbles: true }));
  el.classList.add("border-warning");
  el.focus();
});
