// Quick-update controls: a drop-down marked data-autosubmit saves as soon as a value is picked.
document.addEventListener("change", function (e) {
  var el = e.target;
  if (el.matches && el.matches("select[data-autosubmit]") && el.value && el.form) {
    el.disabled = false;
    el.form.requestSubmit ? el.form.requestSubmit() : el.form.submit();
  }
});
