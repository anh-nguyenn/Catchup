// Catchup website: the tally counts up once, the copy buttons copy, and picking a
// decision marks the lines it cites in the diff.
(function () {
  "use strict";
  var calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var status = document.querySelector(".status");

  function say(text) {
    if (status) { status.textContent = text; }
  }

  // The tally
  var numbers = Array.prototype.slice.call(document.querySelectorAll(".score dd[data-count]"));
  if (!calm && numbers.length) {
    numbers.forEach(function (dd) { dd.textContent = "0"; });
    var row = 0, shown = 0;
    var tick = function () {
      var dd = numbers[row];
      if (!dd) { return; }
      var target = Number(dd.getAttribute("data-count"));
      shown += 1;
      dd.textContent = String(shown);
      if (shown >= target) {
        dd.classList.add("landed");
        row += 1;
        shown = 0;
        window.setTimeout(tick, 260);
      } else {
        window.setTimeout(tick, 130);
      }
    };
    window.setTimeout(tick, 350);
  }

  // Copy buttons
  Array.prototype.forEach.call(document.querySelectorAll("[data-copy]"), function (button) {
    var source = document.getElementById(button.getAttribute("data-copy"));
    if (!source) { return; }
    var label = button.textContent;
    var timer;
    button.addEventListener("click", function () {
      var text = source.textContent;
      var done = function () {
        button.textContent = "Copied";
        button.classList.add("is-done");
        say("Copied: " + text);
        window.clearTimeout(timer);
        timer = window.setTimeout(function () {
          button.textContent = label;
          button.classList.remove("is-done");
        }, 1600);
      };
      var select = function () {
        var range = document.createRange();
        range.selectNodeContents(source);
        var picked = window.getSelection();
        picked.removeAllRanges();
        picked.addRange(range);
        say("Selected. Press copy on your keyboard.");
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, select);
      } else {
        select();
      }
    });
  });

  // The card and the diff
  var picks = Array.prototype.slice.call(document.querySelectorAll(".pick"));
  var diff = document.querySelector(".diff-scroll");
  var evidence = document.querySelector(".evidence");
  var cited = document.querySelector(".diff-bar .cited");
  var next = document.querySelector(".diff-bar .next");
  var verdicts = { ok: document.getElementById("v-ok"), refused: document.getElementById("v-refused") };
  var marked = [];
  var at = 0;

  function rowHeight() {
    return parseFloat(window.getComputedStyle(diff).lineHeight) || 24;
  }

  // Where a line sits inside the scrolling diff, whatever its offset parent is.
  function place(line) {
    var box = line.getBoundingClientRect();
    var top = box.top - diff.getBoundingClientRect().top + diff.scrollTop;
    return { top: top, bottom: top + box.height };
  }

  function scrollDiff(top, smooth) {
    var unit = rowHeight();
    top = Math.max(0, Math.round(top / unit) * unit);  // whole lines, so none is cut by the frame
    if (diff.scrollTo) {
      diff.scrollTo({ top: top, behavior: smooth && !calm ? "smooth" : "auto" });
    } else {
      diff.scrollTop = top;
    }
  }

  // Shows every marked line at once when they fit, and otherwise the one at `at`,
  // with a button to the next.
  function frame(smooth) {
    if (!marked.length) { return; }
    var name = diff.querySelector(".file-name");
    var head = name ? name.offsetHeight : 0;
    var room = diff.clientHeight - head;
    var first = place(marked[0]);
    var last = place(marked[marked.length - 1]);
    var fits = last.bottom - first.top <= room - rowHeight() * 2;
    var word = marked.length === 1 ? "1 marked line" : marked.length + " marked lines";
    if (fits) {
      scrollDiff(first.top - head - (room - (last.bottom - first.top)) / 2, smooth);
      cited.textContent = word + (marked.length > 1 ? ", both in view" : "");
    } else {
      scrollDiff(place(marked[at]).top - head - room / 3, smooth);
      cited.textContent = "Marked line " + (at + 1) + " of " + marked.length;
    }
    next.hidden = fits;
  }

  function choose(pick, smooth) {
    var before = pick.getBoundingClientRect().top;
    var made = Boolean(pick.closest(".fake"));
    picks.forEach(function (other) {
      var on = other === pick;
      other.setAttribute("aria-pressed", on ? "true" : "false");
      var detail = document.getElementById(other.getAttribute("aria-controls") || "");
      // The made-up decision leaves the card as it is: closing a detail would move the page.
      if (detail && !made) { detail.hidden = !on; }
    });
    var refused = pick.getAttribute("data-verdict") === "refused";
    verdicts.ok.hidden = refused;
    verdicts.refused.hidden = !refused;
    evidence.classList.toggle("is-refused", refused);

    Array.prototype.forEach.call(diff.querySelectorAll(".hit, .miss"), function (line) {
      line.classList.remove("hit", "miss");
    });
    marked = [];
    pick.getAttribute("data-lines").split(" ").forEach(function (id) {
      var line = document.getElementById(id);
      if (!line) { return; }
      line.classList.add(refused ? "miss" : "hit");
      marked.push(line);
    });
    marked.sort(function (a, b) { return place(a).top - place(b).top; });
    at = 0;

    // Keep what was clicked under the pointer when the card above it changed height.
    var moved = pick.getBoundingClientRect().top - before;
    if (moved) {
      try {
        window.scrollBy({ top: moved, behavior: "instant" });  // not the page's smooth scroll
      } catch (e) {
        window.scrollBy(0, moved);
      }
    }
    frame(smooth);
    if (smooth) {
      // A pick the visitor made: say what the script answered, and bring a refusal into view.
      var shown = refused ? verdicts.refused : verdicts.ok;
      say(shown.textContent.replace(/\s+/g, " ").trim() + " " + cited.textContent);
      if (refused) { shown.scrollIntoView({ block: "nearest", behavior: calm ? "auto" : "smooth" }); }
    }
  }

  if (diff && picks.length && cited && next && evidence && verdicts.ok && verdicts.refused) {
    picks.forEach(function (pick) {
      pick.addEventListener("click", function () { choose(pick, true); });
    });
    next.addEventListener("click", function () {
      at = (at + 1) % marked.length;
      frame(true);
      say(cited.textContent);
    });
    choose(document.querySelector('.pick[aria-pressed="true"]') || picks[0], false);
  }
})();
