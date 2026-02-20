// account button dropdown activation upon clicking
document.addEventListener("DOMContentLoaded", function () {
  const dropdown = document.querySelector(".account-dropdown");
  const button = dropdown.querySelector(".account-btn");

  button.addEventListener("click", function (e) {
    e.stopPropagation();
    dropdown.classList.toggle("open");
  });

  document.addEventListener("click", function () {
    dropdown.classList.remove("open");
  });
});