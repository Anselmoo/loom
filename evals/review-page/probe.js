// Behaviour probe for the question page (owner bugs: sticky strip, typed "change" answer).
// Injected at the end of a copy of QUESTIONS.html; writes CHECK PASS or CHECK FAIL lines into the DOM.
(function () {
  const out = [];
  const ok = (cond, what) => out.push((cond ? "ok   " : "FAIL ") + what);
  const strip = document.getElementById("strip");
  const cs = getComputedStyle(strip);
  ok(cs.position === "sticky", "strip is position: sticky (got " + cs.position + ")");
  ok(cs.backgroundColor !== "rgba(0, 0, 0, 0)" && cs.backgroundColor !== "transparent", "strip has a background");
  window.scrollTo(0, document.body.scrollHeight);
  const r = strip.getBoundingClientRect();
  ok(r.top >= -1 && r.top <= 2 && r.bottom > 0, "strip stays at the top after scrolling (top " + Math.round(r.top) + ")");
  const item = DATA.items[0];
  const cardEl = document.getElementById(item.id);
  cardEl.querySelector('.choices button[data-v="keep"]').click();
  const ta = cardEl.querySelector("textarea");
  ok(!!ta, "choosing change opens a textarea in the card");
  if (ta) {
    ok(ta.value === item.change, "textarea is prefilled with the proposed text");
    ta.value = "typed by the owner\nsecond line";
    ta.dispatchEvent(new Event("input", { bubbles: true }));
  }
  const block = document.getElementById("block").textContent;
  ok(block.includes(item.id + ": change: typed by the owner second line"), "answer block uses the typed text");
  ok(!block.includes("<write the new answer here>"), "no placeholder in the answer block");
  const pass = out.every(l => l.startsWith("ok"));
  const pre = document.createElement("pre");
  pre.id = "check-result";
  pre.textContent = out.join("\n") + "\n" + (pass ? "CHECK PASS" : "CHECK FAIL");
  document.body.appendChild(pre);
})();
