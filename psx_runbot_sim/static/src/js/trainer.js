/** psx_runbot_sim trainer console. Plain DOM code, no framework: every button
 * calls a psx.sim.trainer method through /sim/trainer/call, and the live
 * panels are redrawn from /sim/trainer/state every two seconds. */
(function () {
    "use strict";
    const root = document.getElementById("psx_console");
    if (!root) {
        return;
    }
    const $ = (id) => document.getElementById(id);
    const esc = (value) => String(value == null ? "" : value).replace(/[&<>"']/g, (c) => (
        {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
    const BADGES = {
        done: "success", success: "success", ok: "success", delivered: "success",
        active: "primary", pending: "warning", testing: "primary", waiting: "secondary", queued: "warning", running: "success",
        held: "warning", failed: "danger", failure: "danger", error: "danger", ko: "danger", killed: "danger",
        warn: "warning", WARNING: "warning", ERROR: "danger", not_sent: "secondary", skipped: "secondary", manual: "secondary",
    };
    // runbot log messages use markdown links: [3](/runbot/batch/3)
    const MD_LINK = /\[([^\]]+)\]\((\/[^)\s]*)\)/g;
    const md = (value) => esc(value).replace(MD_LINK, '<a href="$2" target="_blank">$1</a>');
    const badge = (text) => (text ? `<span class="badge text-bg-${BADGES[text] || "secondary"}">${esc(text)}</span>` : "");
    // trainer notes (storyboard.py, "Notes"): blank line = new section, "Heading:" lines,
    // "- " bullets, "1. " numbered steps, "Key point:" callout; inline **bold** and `code`
    const inline = (value) => esc(value)
        .replace(/`([^`]+)`/g, "<code>$1</code>")
        .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
    function notes(text) {
        return String(text || "").trim().split(/\n\s*\n/).map((block) => {
            let html = "";
            let list = "";
            const close = () => {
                if (list) {
                    html += `</${list}>`;
                    list = "";
                }
            };
            for (const raw of block.split("\n")) {
                const line = raw.trim();
                const item = line.match(/^(?:(-)|\d+\.)\s+(.*)$/);
                if (item) {
                    const kind = item[1] ? "ul" : "ol";
                    if (list !== kind) {
                        close();
                        html += `<${kind}>`;
                        list = kind;
                    }
                    html += `<li>${inline(item[2])}</li>`;
                    continue;
                }
                close();
                if (!line) {
                    continue;
                } else if (line.startsWith("Key point:")) {
                    html += `<div class="psx-note-key"><b>Key point:</b>${inline(line.slice("Key point:".length))}</div>`;
                } else if (/^[^:]{1,60}:$/.test(line)) {
                    html += `<div class="psx-note-h">${inline(line.slice(0, -1))}</div>`;
                } else {
                    html += `<p>${inline(line)}</p>`;
                }
            }
            close();
            return `<div class="psx-note-sec">${html}</div>`;
        }).join("");
    }
    // scopes (Part 6, three nested rings), in the colours of the slide chips and rings
    const SCOPES = {"MY BUNDLE": "#0f8b8d", "MY CLIENT PROJECT": "#e07b00", SHARED: "#e4572e"};
    const scopeBadge = (scope) => `<span class="badge ms-1" style="background:${SCOPES[scope] || "#6c757d"};color:#fff" title="Who this change reaches">${esc(scope)}</span>`;

    let state = null;
    let currentPart = null;
    try {
        currentPart = window.localStorage.getItem("psx_part");
    } catch {
        currentPart = null;
    }
    let busy = false;

    async function rpc(url, params) {
        const response = await fetch(url, {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({jsonrpc: "2.0", method: "call", params: params || {}}),
        });
        const data = await response.json();
        if (data.error) {
            throw new Error((data.error.data && data.error.data.message) || data.error.message || "Server error");
        }
        return data.result;
    }

    function toast(html, kind) {
        const node = document.createElement("div");
        node.className = `alert alert-${kind || "info"} shadow-sm mb-2`;
        node.innerHTML = html;
        $("psx_toast").prepend(node);
        setTimeout(() => node.remove(), kind === "danger" ? 12000 : 7000);
    }

    async function call(method, args, model) {
        if (busy) {
            return null;
        }
        busy = true;
        root.style.cursor = "progress";
        try {
            const res = await rpc("/sim/trainer/call", {method, args: args || {}, model: model || "trainer"});
            if (!res.ok) {
                toast(esc(res.error), "danger");
                return null;
            }
            const result = res.result;
            if (result && result.restarting) {
                waitForRestart(result.name, result.saving);
            } else if (result && result.message) {
                toast(result.message, "success");
            }
            return result === null || result === undefined ? true : result;
        } catch (e) {
            toast(esc(e.message), "danger");
            return null;
        } finally {
            busy = false;
            root.style.cursor = "";
            refresh();
        }
    }

    function waitForRestart(name, saving) {
        $("psx_overlay_text").textContent = `${saving ? "Saving" : "Restoring"} "${name}"… the simulator restarts, this page reloads by itself.`;
        $("psx_overlay").style.display = "flex";
        let sawDown = false;
        const started = Date.now();
        const timer = setInterval(async () => {
            let up = false;
            try {
                await rpc("/sim/trainer/state", {});
                up = true;
            } catch {
                sawDown = true;
            }
            const elapsed = Date.now() - started;
            if ((up && (sawDown || elapsed > 25000)) || elapsed > 90000) {
                clearInterval(timer);
                window.location.reload();
            }
        }, 1000);
    }

    // rendering ---------------------------------------------------------------
    function renderParts() {
        const parts = state.parts;
        if (!currentPart || !parts.some((p) => p.key === currentPart)) {
            currentPart = parts[0].key;
        }
        $("psx_parts").innerHTML = parts.map((p) => `
            <li class="nav-item"><a href="#" class="nav-link py-1 ${p.key === currentPart ? "active" : ""}" data-part="${esc(p.key)}">
                ${p.number}. ${esc(p.title)}</a></li>`).join("");
        const part = parts.find((p) => p.key === currentPart);
        const steps = part.steps.map((s, i) => `
            <div class="card mb-2 psx-step ${s.done ? "done" : ""}">
                <div class="card-body py-2">
                    <div class="d-flex align-items-start gap-2">
                        <span class="text-muted">${i + 1}</span>
                        <div class="flex-grow-1">
                            <div class="fw-bold">${esc(s.label)}
                                ${s.scope ? scopeBadge(s.scope) : ""}
                                ${s.optional ? '<span class="badge text-bg-light border ms-1" title="Run it if time allows">optional</span>' : ""}
                                ${s.done ? '<span class="text-success ms-1" title="Run in this session">✓</span>' : ""}
                            </div>
                            ${s.ask ? `<div class="alert alert-warning py-1 px-2 my-1 psx-ask" title="Ask the room before clicking: take two or three answers, then show"><b>ASK:</b> “${esc(s.ask)}”</div>` : ""}
                            <div class="say psx-note text-body-secondary mt-1">${notes(s.say)}</div>
                            <div class="mt-2 d-flex flex-wrap gap-2">
                                ${s.links.map((l) => `<a class="small" target="_blank" rel="noopener" href="${esc(l.url)}"${l.external ? ' title="External site, opens the real page"' : ""}>${esc(l.label)} ↗${l.external ? ' <span class="badge text-bg-light border">external</span>' : ""}</a>`).join("")}
                                <span class="small text-muted ms-auto">${esc(s.covers.join(", "))}</span>
                            </div>
                        </div>
                        <div class="d-flex flex-column gap-1">
                        ${s.has_action
                            ? `<button class="btn btn-sm ${s.done ? "btn-outline-primary" : "btn-primary"} text-nowrap" data-step="${esc(s.key)}">${s.done ? "Run again" : "Run"}</button>`
                            : '<span class="badge text-bg-light border">show</span>'}
                        ${s.followup ? `<button class="btn btn-sm btn-outline-secondary text-nowrap" data-step="${esc(s.key)}" data-followup="1">${esc(s.followup)}</button>` : ""}
                        </div>
                    </div>
                </div>
            </div>`).join("");
        $("psx_part").innerHTML = `
            <div class="d-flex align-items-start gap-3 mb-2">
                <div class="flex-grow-1"><h5 class="mb-1">Part ${part.number}: ${esc(part.title)} <span class="text-muted fw-normal">(${part.minutes} min${part.demo_minutes ? `, ${part.demo_minutes} demo` : ""})</span>
                    ${part.demo ? "" : '<span class="badge text-bg-light border align-middle" title="Slides only: no simulator demo in this part">no demo</span>'}</h5>
                    <div class="small text-muted mb-1" title="The article section the slide footers point to: for later, not read in the session">Article: ${esc(part.article)}</div>
                    <div class="psx-note text-body-secondary">${notes(part.intro)}</div></div>
                ${part.has_state && part.demo ? `<button class="btn btn-sm btn-outline-danger text-nowrap" data-goto="${esc(part.key)}"
                    data-confirm="Restore the prepared state of part ${part.number}? Everything done since is lost."
                    ${part.prepared ? "" : 'disabled title="Not prepared yet: run ./psxsim prepare"'}>Start of part ${part.number}</button>` : ""}
            </div>${steps}`;
    }

    function renderTimeline() {
        const tl = state.timeline;
        if (!tl.pr) {
            $("psx_timeline").innerHTML = '<div class="text-muted">No pull request yet. Run a step to open one.</div>';
            return;
        }
        const pr = tl.pr;
        const overall = {success: "All checks have passed", failure: "Some checks were not successful", pending: "Some checks haven't completed yet", none: "No checks reported yet"}[tl.overall];
        const overallClass = {success: "success", failure: "danger", pending: "warning", none: "secondary"}[tl.overall];
        const stages = tl.stages.map((s) => `
            <div class="psx-stage ${esc(s.state)}">
                <div class="d-flex align-items-center gap-2"><b>${esc(s.label)}</b> ${badge(s.state)}
                    ${s.held && s.state !== "held" ? '<span class="badge text-bg-light border" title="This stage is held">hold</span>' : ""}
                    <span class="text-body-secondary">${esc(s.detail)}</span></div>
                <div class="rows">${s.rows.map((r) => `<div>${badge(r.badge)} ${r.extra && r.extra.startsWith("/")
                    ? `<a href="${esc(r.extra)}" target="_blank">${esc(r.text)}</a>` : md(r.text) + (r.extra ? ` <span class="text-muted">${esc(r.extra)}</span>` : "")}</div>`).join("")}</div>
            </div>`).join("");
        const checks = tl.checks.map((c) => `
            <li class="list-group-item py-1 d-flex align-items-center gap-2">
                ${badge(c.github || "not sent")} <b>${esc(c.context)}</b>
                <span class="text-muted small text-truncate">${esc(c.description)}</span>
                ${c.unsent ? `<span class="badge text-bg-light border ms-auto" title="Created by runbot, not sent to GitHub yet">runbot: ${esc(c.runbot)}</span>` : ""}
                ${c.url ? `<a class="small ${c.unsent ? "" : "ms-auto"}" target="_blank" href="${esc(c.url)}">Details</a>` : ""}
            </li>`).join("");
        const links = [
            `<a target="_blank" href="${esc(pr.url)}">PR page ↗</a>`,
            tl.bundle ? `<a target="_blank" href="/runbot/bundle/${tl.bundle.id}">bundle ${esc(tl.bundle.name)} ↗</a>` : "",
            tl.batch ? `<a target="_blank" href="/runbot/batch/${tl.batch.id}">batch ${tl.batch.id} ↗</a>` : "",
        ].filter(Boolean).join(" · ");
        $("psx_timeline").innerHTML = `
            <div class="d-flex align-items-baseline gap-2"><h6 class="mb-0">${esc(pr.repo)} #${pr.number}</h6> ${badge(pr.state)}
                <span class="small text-muted">${esc(pr.author)}</span></div>
            <div class="mb-1">${esc(pr.title)} <span class="text-muted small"><code>${esc(pr.head)}</code> → <code>${esc(pr.base)}</code> @ ${esc(pr.sha)}</span></div>
            <div class="small mb-2">${links}</div>
            ${stages}
            <div class="card mt-2"><div class="card-header py-1 bg-${overallClass}-subtle"><b>${overall}</b> <span class="small text-muted">as GitHub lists them on the PR</span></div>
                <ul class="list-group list-group-flush">${checks || '<li class="list-group-item py-1 text-muted">none</li>'}</ul></div>`;
    }

    function renderSide() {
        const focus = state.timeline.pr;
        $("psx_prs").innerHTML = state.open_prs.length ? `<table class="table table-sm align-middle mb-0"><tbody>${state.open_prs.map((p) => `
            <tr class="${focus && focus.repo === p.repo && focus.number === p.number ? "table-active" : ""}">
                <td>${badge(p.overall === "none" ? "" : p.overall)}</td>
                <td><a href="#" data-pr="focus" data-repo="${esc(p.repo)}" data-number="${p.number}" title="Follow this PR on the timeline">
                    ${esc(p.repo.split("/")[1])} #${p.number}</a> ${p.draft ? '<span class="badge text-bg-secondary">draft</span>' : ""}
                    <div class="small text-muted"><code>${esc(p.head)}</code></div></td>
                <td class="text-end text-nowrap">
                    ${p.draft ? `<button class="btn btn-sm btn-outline-secondary py-0" data-pr="ready" data-repo="${esc(p.repo)}" data-number="${p.number}">Ready</button>` : ""}
                    <button class="btn btn-sm btn-outline-secondary py-0" data-pr="push" data-repo="${esc(p.repo)}" data-number="${p.number}" title="Push a green commit">Push</button>
                    <button class="btn btn-sm btn-outline-secondary py-0" data-pr="merge" data-repo="${esc(p.repo)}" data-number="${p.number}">Merge</button>
                    <button class="btn btn-sm btn-outline-secondary py-0" data-pr="close" data-repo="${esc(p.repo)}" data-number="${p.number}">Close</button>
                </td></tr>`).join("")}</tbody></table>` : '<div class="text-muted small">none</div>';
        const eng = state.engine;
        $("psx_engine").innerHTML = eng.hosts.map((h) => `<div>${badge(h.state === "running" ? "running" : h.state === "paused" ? "held" : "failed")}
            ${esc(h.name)} <span class="text-muted">${esc(h.role)}, ${h.slots} slot(s)${h.age === null ? "" : `, last loop ${h.age} s ago`}${h.state === "not running" ? " (not running: ./psxsim start)" : ""}</span></div>`).join("")
            + `<div class="mt-1">Builds: ${eng.builds.pending} pending, ${eng.builds.testing} testing.</div>`;
        const tl = state.timeline;
        const sm = $("psx_step_mode");
        sm.textContent = `Step mode: ${tl.step_mode ? "on" : "off"}`;
        sm.className = `btn ${tl.step_mode ? "btn-warning" : "btn-outline-secondary"}`;
        $("psx_next_stage").disabled = !tl.held.length;
        const paused = tl.held.includes("builds");
        $("psx_pause").textContent = paused ? "Resume builder" : "Pause builder";
        $("psx_pause").className = `btn btn-sm ${paused ? "btn-warning" : "btn-outline-secondary"}`;
        $("psx_screenshot").textContent = `Screenshot mode: ${state.screenshot_mode ? "on" : "off"}`;
        $("psx_screenshot").className = `btn btn-sm ${state.screenshot_mode ? "btn-dark" : "btn-outline-secondary"}`;
        root.querySelectorAll("[data-speed]").forEach((b) => b.classList.toggle("active", b.dataset.speed === state.speed.preset));
        $("psx_holds").innerHTML = tl.stages.map((s) => `<label class="me-2"><input type="checkbox" data-hold="${esc(s.key)}" ${s.held ? "checked" : ""}/> ${esc(s.label)}</label>`).join("");
        const form = $("psx_speed_form");
        if (!form.contains(document.activeElement)) {
            for (const name of ["step_seconds", "process_delay", "status_delay", "slots"]) {
                form.elements[name].value = state.speed[name];
            }
        }
        $("psx_snapshots").innerHTML = state.snapshots.map((n) => `<button class="btn btn-sm btn-outline-secondary" data-goto="${esc(n)}"
            data-confirm="Restore snapshot ${esc(n)}? Everything done since is lost.">${esc(n)}</button>`).join("") || '<span class="text-muted small">none</span>';
    }

    let lastParts = "";
    function render() {
        const partsKey = JSON.stringify(state.parts) + currentPart;
        if (partsKey !== lastParts) {
            lastParts = partsKey;
            renderParts();
        }
        renderTimeline();
        renderSide();
    }

    async function refresh() {
        try {
            const fresh = await rpc("/sim/trainer/state", {});
            if (fresh.switched) {
                showSwitched(fresh.switched);
                return;
            }
            hideSwitched();
            state = fresh;
            render();
        } catch {
            // the server is restarting or the session expired: the next poll retries
        }
    }

    function showSwitched(login) {
        let bar = $("psx_switched");
        if (!bar) {
            bar = document.createElement("div");
            bar.id = "psx_switched";
            bar.className = "alert alert-warning m-0 rounded-0 text-center";
            root.prepend(bar);
        }
        bar.innerHTML = `This browser is now logged in as <b>${esc(login)}</b>: the console is paused. `
            + '<a class="btn btn-sm btn-primary ms-2" href="/sim/as/admin?redirect=/sim/trainer">Back to the console as admin</a>';
    }

    function hideSwitched() {
        const bar = $("psx_switched");
        if (bar) {
            bar.remove();
        }
    }

    function showConfig(title, data) {
        const out = $("psx_config_out");
        out.style.display = "block";
        out.textContent = `${title}\n\n${typeof data === "string" ? data : JSON.stringify(data, null, 1)}`;
    }

    function formatChanges(rows) {
        if (!rows.length) {
            return "No difference.";
        }
        return rows.map((r) => `${r.change.toUpperCase().padEnd(8)} ${r.model}: ${r.record}`
            + Object.entries(r.fields || {}).map(([f, v]) => `\n           ${f}: ${JSON.stringify(v[0])} -> ${JSON.stringify(v[1])}`).join("")).join("\n");
    }

    function formatWhatif(res) {
        const lines = ["SLOTS"];
        for (const s of res.slots) {
            lines.push(`  ${s.trigger.padEnd(34)} ${s.starts ? "starts " : "no build"} config ${s.config}  contexts: ${s.contexts.join(", ") || "-"}`);
        }
        lines.push("", "COMMITS");
        for (const c of res.commits) {
            lines.push(`  ${c.repo.padEnd(16)} ${c.sha}  ${c.match_type.padEnd(11)} ${c.subject}`);
        }
        if (res.warnings.length) {
            lines.push("", "BATCH LOG", ...res.warnings.map((w) => `  ${w.replace(MD_LINK, "$1")}`));
        }
        return lines.join("\n");
    }

    // events ------------------------------------------------------------------
    root.addEventListener("click", async (ev) => {
        if (!state) {
            return;
        }
        const el = ev.target.closest("[data-part],[data-step],[data-goto],[data-pr],[data-call],[data-speed],#psx_step_mode,#psx_next_stage,#psx_pause,#psx_screenshot,#psx_drift,#psx_refs");
        if (!el) {
            return;
        }
        if (el.tagName === "A" || el.tagName === "BUTTON") {
            ev.preventDefault();
        }
        if (el.dataset.part) {
            currentPart = el.dataset.part;
            try {
                window.localStorage.setItem("psx_part", currentPart);
            } catch {
                // private mode: the choice just does not persist
            }
            render();
        } else if (el.dataset.step) {
            await call("run_step", el.dataset.followup ? {step_key: el.dataset.step, followup: true} : {step_key: el.dataset.step});
        } else if (el.dataset.goto) {
            if (window.confirm(el.dataset.confirm || `Restore ${el.dataset.goto}?`)) {
                if (state.parts.some((p) => p.key === el.dataset.goto)) {
                    // "Start of part N" or the partN snapshot: open that part after the reload
                    currentPart = el.dataset.goto;
                    try {
                        window.localStorage.setItem("psx_part", currentPart);
                    } catch {
                        // private mode: the choice just does not persist
                    }
                }
                await call("goto", {name: el.dataset.goto});
            }
        } else if (el.dataset.pr) {
            await call("pr_action", {repo: el.dataset.repo, number: Number(el.dataset.number), action: el.dataset.pr});
        } else if (el.dataset.call) {
            await call(el.dataset.call, {});
        } else if (el.dataset.speed) {
            await call("set_speed", {preset: el.dataset.speed});
        } else if (el.id === "psx_step_mode") {
            await call("set_step_mode", {on: !state.timeline.step_mode});
        } else if (el.id === "psx_next_stage") {
            const stage = await call("next_stage", {});
            if (typeof stage === "string" && stage.startsWith("wait:")) {
                toast(`Stage <b>${esc(stage.slice(5))}</b> is still happening: wait for it on the timeline.`, "secondary");
            } else if (typeof stage === "string" && stage) {
                toast(`Released: <b>${esc(stage)}</b>`, "info");
            } else if (stage === true || stage === "") {
                toast("Nothing is waiting behind a hold right now.", "secondary");
            }
        } else if (el.id === "psx_pause") {
            await call("do_pause_builder", {on: !state.timeline.held.includes("builds")});
        } else if (el.id === "psx_screenshot") {
            await call("set_screenshot_mode", {on: !state.screenshot_mode});
        } else if (el.id === "psx_drift") {
            const rows = await call("drift", {}, "config");
            if (rows && rows !== true) {
                showConfig("Local changes since the export was loaded (replay these on psxrunbot):", formatChanges(rows));
            } else if (rows === true) {
                showConfig("Local changes since the export was loaded:", "No difference.");
            }
        } else if (el.id === "psx_refs") {
            const res = await call("fetch_preview", {repo_name: $("psx_refs_repo").value}, "config");
            if (res && res !== true) {
                showConfig(`Refs fetched for ${$("psx_refs_repo").value}`,
                    `REFSPECS\n${res.refspecs.map((r) => `  ${r}`).join("\n")}\n\nMATCHING REFS ON THE SIMULATED GITHUB\n${res.refs.map((r) => `  ${r}`).join("\n") || "  none"}\n\nNOT FETCHED\n${res.skipped.map((r) => `  ${r}`).join("\n") || "  none"}\n\nGIT CONFIG\n${res.config}`);
            }
        }
    });

    root.addEventListener("change", async (ev) => {
        if (ev.target.dataset && ev.target.dataset.hold) {
            await call("toggle_hold", {stage: ev.target.dataset.hold});
        }
    });

    $("psx_push_form").addEventListener("submit", async (ev) => {
        ev.preventDefault();
        const f = ev.target.elements;
        await call("developer_push", {repo: f.repo.value, branch: f.branch.value.trim(), base: f.base.value.trim() || "19.0",
            kind: f.kind.value, open_pr: f.open_pr.checked, draft: f.draft.checked});
    });
    $("psx_speed_form").addEventListener("submit", async (ev) => {
        ev.preventDefault();
        const f = ev.target.elements;
        await call("set_speed", {step_seconds: Number(f.step_seconds.value), process_delay: Number(f.process_delay.value),
            status_delay: Number(f.status_delay.value), slots: Number(f.slots.value)});
    });
    $("psx_snapshot_form").addEventListener("submit", async (ev) => {
        ev.preventDefault();
        const name = ev.target.elements.name.value.trim();
        if (name) {
            await call("snapshot", {name});
        }
    });
    $("psx_whatif_form").addEventListener("submit", async (ev) => {
        ev.preventDefault();
        const f = ev.target.elements;
        const res = await call("whatif", {project: f.project.value, bundle: f.bundle.value, draft: f.draft.checked, modules: f.modules.value.trim() || null}, "config");
        if (res && res !== true) {
            showConfig(`What would happen: ${f.project.value}, ${f.bundle.value}${f.draft.checked ? ", draft" : ""} (prepared by the engine, rolled back)`, formatWhatif(res));
        }
    });

    refresh();
    setInterval(() => {
        if (!busy) {
            refresh();
        }
    }, 2000);
})();
