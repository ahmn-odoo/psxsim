/** psx_runbot_sim: a small chip on runbot pages showing which demo user is
 * logged in (basic, advanced, admin) with links to switch. Hidden when the
 * trainer console's "Screenshot mode" is on. */
(function () {
    "use strict";
    async function load() {
        let data;
        try {
            const response = await fetch("/sim/chip", {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({jsonrpc: "2.0", method: "call", params: {}}),
            });
            data = (await response.json()).result;
        } catch {
            return;
        }
        if (!data || !data.show) {
            return;
        }
        const here = encodeURIComponent(window.location.pathname + window.location.search);
        const chip = document.createElement("div");
        chip.id = "psx_sim_chip";
        chip.style.cssText = "position:fixed;right:12px;bottom:12px;z-index:1050;font-size:12px;opacity:0.92;";
        chip.className = "bg-body border rounded shadow-sm px-2 py-1";
        const current = data.users.find((u) => u.current);
        const label = document.createElement("span");
        label.textContent = `sim: ${current ? current.login + " (" + current.level + ")" : data.login} `;
        chip.appendChild(label);
        for (const user of data.users.filter((u) => !u.current)) {
            const link = document.createElement("a");
            link.href = `/sim/as/${encodeURIComponent(user.login)}?redirect=${here}`;
            link.textContent = user.login;
            link.title = `Switch to ${user.name}`;
            link.className = "ms-1";
            chip.appendChild(link);
        }
        const console_ = document.createElement("a");
        console_.href = "/sim/trainer";
        console_.textContent = "console";
        console_.className = "ms-2";
        chip.appendChild(console_);
        document.body.appendChild(chip);
    }
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", load);
    } else {
        load();
    }
})();
