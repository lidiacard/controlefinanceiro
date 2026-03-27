(() => {
    const menus = document.querySelectorAll(".acoes-menu, .obs-menu");
    const dropdownOffset = 12;

    const posicionarDropdown = (menu) => {
        const dropdown = menu.querySelector(".acoes-dropdown, .obs-dropdown");
        const summary = menu.querySelector(".acoes-toggle, .obs-toggle");
        if (!dropdown) return;
        if (!summary) return;

        menu.classList.remove("drop-up");
        dropdown.style.visibility = "hidden";
        dropdown.style.left = "0px";
        dropdown.style.top = "0px";

        const summaryRect = summary.getBoundingClientRect();
        const dropdownHeight = dropdown.offsetHeight || 120;
        const dropdownWidth = dropdown.offsetWidth || 180;
        const spaceBelow = window.innerHeight - summaryRect.bottom;

        if (spaceBelow < dropdownHeight + dropdownOffset) {
            menu.classList.add("drop-up");
        }

        let top = summaryRect.bottom + 6;
        if (menu.classList.contains("drop-up")) {
            top = summaryRect.top - dropdownHeight - 6;
        }

        let left = summaryRect.right - dropdownWidth;
        if (left < 8) {
            left = 8;
        }

        const maxLeft = window.innerWidth - dropdownWidth - 8;
        if (left > maxLeft) {
            left = maxLeft;
        }

        if (top < 8) {
            top = 8;
        }

        dropdown.style.left = `${left}px`;
        dropdown.style.top = `${top}px`;
        dropdown.style.visibility = "visible";
    };

    menus.forEach((menu) => {
        menu.addEventListener("toggle", () => {
            const dropdown = menu.querySelector(".acoes-dropdown, .obs-dropdown");
            if (!menu.open) {
                if (dropdown) {
                    dropdown.style.visibility = "";
                    dropdown.style.left = "";
                    dropdown.style.top = "";
                }
                return;
            }
            posicionarDropdown(menu);
            menus.forEach((other) => {
                if (other !== menu) {
                    other.open = false;
                }
            });
        });
    });

    document.addEventListener("click", (event) => {
        menus.forEach((menu) => {
            if (!menu.contains(event.target)) {
                menu.open = false;
            }
        });
    });

    window.addEventListener("resize", () => {
        menus.forEach((menu) => {
            if (menu.open) {
                posicionarDropdown(menu);
            }
        });
    });

    window.addEventListener("scroll", () => {
        menus.forEach((menu) => {
            if (menu.open) {
                posicionarDropdown(menu);
            }
        });
    }, true);
})();
