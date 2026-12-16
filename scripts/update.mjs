import fs from "fs";
import path from "path";
import { execFileSync } from "child_process";
import { createRequire } from "module";

const require = createRequire(import.meta.url);
let playwright;
try {
  playwright = require("playwright");
} catch {
  playwright = require("/home/adrian/GIT/playwright/node_modules/playwright");
}
const { chromium } = playwright;

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), "..");
const TMP_RAW = path.join(ROOT, "tmp_raw");
const IMG_DIR = path.join(ROOT, "img");

// Stop scheduled runs after Friday 18.12.2026 22:00 CET (21:00 UTC)
const CUTOFF_ISO = "2026-12-18T22:00:00+01:00";
if (process.env.GITHUB_EVENT_NAME === "schedule" && Date.now() > Date.parse(CUTOFF_ISO)) {
  console.log(`Past cutoff (${CUTOFF_ISO}). Skipping scheduled update.`);
  process.exit(0);
}

fs.mkdirSync(TMP_RAW, { recursive: true });
fs.mkdirSync(IMG_DIR, { recursive: true });

function parsePrices(zoneButtons) {
  const prices = { vip: "", std: "", promo: "", sup: "" };
  let vipSoldOut = false;
  for (const b of zoneButtons) {
    if (/WYPRZEDANA/i.test(b) && /VIP/i.test(b)) vipSoldOut = true;
    const m = b.match(/(Super Promo|Promo|Standard|VIP)\s+(\d+,\d+\s*zł)/i);
    if (m) {
      const k = m[1].toLowerCase();
      if (k === "vip") prices.vip = m[2];
      else if (k === "standard") prices.std = m[2];
      else if (k === "promo") prices.promo = m[2];
      else if (k === "super promo") prices.sup = m[2];
    }
  }
  return { prices, vipSoldOut };
}

function classifyAvailability(freePct, vipSoldOut) {
  if (vipSoldOut || freePct < 45) {
    return { status: "busy", statusLabel: "Mocno zajęta" };
  }
  if (freePct < 68) {
    return { status: "mid", statusLabel: "Częściowo zajęta" };
  }
  if (freePct >= 82) {
    return { status: "loose", statusLabel: "Prawie pusta" };
  }
  return { status: "loose", statusLabel: "Dużo miejsc" };
}

async function fetchSessions() {
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({
      locale: "pl-PL",
      userAgent:
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    });
    const page = await context.newPage();
    await page.goto("https://www.multikino.pl/repertuar/krakow/teraz-gramy", {
      waitUntil: "domcontentloaded",
      timeout: 45000,
    });
    await page.waitForTimeout(2000);
    const data = await page.evaluate(async () => {
      const res = await fetch(
        "/api/microservice/showings/cinemas/0005/films?showingDate=2026-12-18T00:00:00&minEmbargoLevel=3&includesSession=true&includeSessionAttributes=true"
      );
      if (!res.ok) throw new Error(`API HTTP ${res.status}`);
      return res.json();
    });

    const films = data.result || data;
    const avengers = films.find((f) => {
      const t = (f.filmTitle || f.title || "").toLowerCase();
      return t.includes("avengers: doomsday") && !t.includes("ukrainian");
    });
    if (!avengers) throw new Error("Nie znaleziono Avengers: Doomsday w repertuarze");

    const sessions = [];
    for (const g of avengers.showingGroups || []) {
      for (const ses of g.sessions || []) {
        const startTime = ses.startTime || "";
        const time = startTime.split("T")[1]?.slice(0, 5) || "";
        const end = (ses.endTime || "").split("T")[1]?.slice(0, 5) || "";
        const attrs = (ses.attributes || []).map((a) => a.shortName || a.name || "");
        const hasSubtitles = attrs.some((a) => a.toUpperCase().includes("NAPISY"));
        const is2Dor3D = attrs.some((a) => a === "2D" || a === "3D");
        if (time >= "13:00" && hasSubtitles && is2Dor3D) {
          sessions.push({
            id: String(ses.sessionId),
            time,
            end,
            attributes: attrs,
            laser: attrs.some((a) => a.toUpperCase().includes("LASER")),
            infinity: attrs.some((a) => a.toUpperCase().includes("INFINITY")),
            format: attrs.includes("3D") ? "3D" : "2D",
            url: "https://www.multikino.pl" + ses.bookingUrl,
          });
        }
      }
    }
    sessions.sort((a, b) => a.time.localeCompare(b.time));
    return sessions;
  } finally {
    await browser.close();
  }
}

async function captureOne(session, idx, total) {
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({
      viewport: { width: 1440, height: 1200 },
      deviceScaleFactor: 2,
      locale: "pl-PL",
      userAgent:
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    });
    const page = await context.newPage();
    console.log(`[${idx + 1}/${total}] Opening ${session.time} (${session.id})...`);
    await page.goto(session.url, { waitUntil: "networkidle", timeout: 50000 });

    try {
      const cookieBtn = page
        .locator('#onetrust-accept-btn-handler, button:has-text("Akceptuję wszystkie pliki cookie")')
        .first();
      if (await cookieBtn.isVisible({ timeout: 2500 })) {
        await cookieBtn.click();
        await page.waitForTimeout(400);
      }
    } catch {}

    await page.waitForSelector(".seat-map-wrapper .seats button", { timeout: 25000 });
    await page.waitForTimeout(1200);

    await page.evaluate(() => {
      for (const b of document.querySelectorAll(".seat-map-wrapper button")) {
        if (b.querySelector("svg") && b.innerText.trim() === "") {
          b.style.visibility = "hidden";
        }
      }
    });

    const baseName = `${session.time.replace(":", "-")}_${session.id}`;
    const rawPng = path.join(TMP_RAW, `${baseName}.png`);
    await page.locator(".seat-map-wrapper").first().screenshot({ path: rawPng });

    const meta = await page.evaluate(() => {
      const sala =
        Array.from(document.querySelectorAll(".seat-map-wrapper *"))
          .map((el) =>
            el.childNodes.length === 1 && el.childNodes[0].nodeType === 3
              ? el.textContent.trim()
              : ""
          )
          .find((t) => /^SALA\s+\d+/i.test(t)) || "";

      const btns = Array.from(document.querySelectorAll(".seats button"));
      let availableSeats = 0;
      let unavailableSeats = 0;
      let wheelchairAvailable = 0;
      for (const b of btns) {
        const aria = (b.getAttribute("aria-label") || "").toLowerCase();
        const isWheelchair = aria.includes("-n");
        const isAvail = aria.includes(", available") && !b.disabled;
        if (isWheelchair) {
          if (isAvail) wheelchairAvailable++;
          continue;
        }
        if (isAvail) availableSeats++;
        else unavailableSeats++;
      }

      const zoneButtons = Array.from(document.querySelectorAll("button"))
        .map((b) => b.innerText.replace(/\s+/g, " ").trim())
        .filter((t) => /(VIP|Standard|Promo|Super Promo)/i.test(t) && /(zł|WYPRZEDANA)/i.test(t));

      return {
        sala: sala ? sala.replace(/^SALA/i, "Sala") : "",
        availableSeats,
        unavailableSeats,
        totalSeats: availableSeats + unavailableSeats,
        wheelchairAvailable,
        zoneButtons: [...new Set(zoneButtons)],
      };
    });

    const { prices, vipSoldOut } = parsePrices(meta.zoneButtons);
    const freePct = meta.totalSeats > 0 ? Math.round((meta.availableSeats / meta.totalSeats) * 100) : 0;
    const { status, statusLabel } = classifyAvailability(freePct, vipSoldOut);

    console.log(
      `[${idx + 1}/${total}] Done ${session.time} (${meta.sala}): ${meta.availableSeats}/${meta.totalSeats} wolnych (${freePct}%)${vipSoldOut ? " [VIP WYPRZEDANE]" : ""}`
    );

    return {
      ...session,
      sala: meta.sala,
      img: `img/${baseName}.webp`,
      rawPng: `${baseName}.png`,
      availableSeats: meta.availableSeats,
      totalSeats: meta.totalSeats,
      freePct,
      vipSoldOut,
      status,
      statusLabel,
      prices,
    };
  } finally {
    await browser.close();
  }
}

async function main() {
  const sessions = await fetchSessions();
  console.log(`Found ${sessions.length} sessions:`, sessions.map((s) => `${s.time}(${s.id})`).join(", "));
  if (!sessions.length) throw new Error("Brak seansów do pobrania!");

  const results = new Array(sessions.length);
  const CONCURRENCY = 3;
  let nextIdx = 0;

  async function worker() {
    while (nextIdx < sessions.length) {
      const i = nextIdx++;
      results[i] = await captureOne(sessions[i], i, sessions.length);
    }
  }
  await Promise.all(Array.from({ length: CONCURRENCY }, () => worker()));

  const now = new Date();
  const updatedAtPl = new Intl.DateTimeFormat("pl-PL", {
    timeZone: "Europe/Warsaw",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(now);

  const payload = {
    updatedAt: now.toISOString(),
    updatedAtPl,
    version: now.getTime(),
    sessions: results,
  };

  fs.writeFileSync(path.join(ROOT, "data.json"), JSON.stringify(payload, null, 2), "utf8");
  console.log("Saved data.json, processing WebP images & collage...");

  execFileSync("python3", [path.join(ROOT, "scripts", "process_images.py")], { stdio: "inherit" });

  // Clean up temporary raw PNGs
  fs.rmSync(TMP_RAW, { recursive: true, force: true });
  // Remove internal rawPng key before final save
  for (const s of payload.sessions) delete s.rawPng;
  fs.writeFileSync(path.join(ROOT, "data.json"), JSON.stringify(payload, null, 2), "utf8");
  console.log("Update complete!");
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
