// Smooth transition effects
document.addEventListener("DOMContentLoaded", function() {
    const fadeElems = document.querySelectorAll('.fade');
    fadeElems.forEach(el => {
        el.style.opacity = 0;
        setTimeout(() => el.style.opacity = 1, 300);
    });
});

// Confirmation before logout
function confirmLogout() {
    return confirm("Are you sure you want to log out?");
}

function toggleReplyForm(id) {
    const form = document.getElementById(`reply-form-${id}`);
    form.classList.toggle('hidden');
}
