// Keeps an unsent report on the phone (IndexedDB, which can hold photos),
// so nothing is lost if the signal drops or the page is closed.
const DB_NAME = "ayt-reports";
const STORE = "drafts";
const KEY = "current";

function open() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => req.result.createObjectStore(STORE);
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function run(mode, fn) {
  const db = await open();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE, mode);
    const req = fn(tx.objectStore(STORE));
    tx.oncomplete = () => { db.close(); resolve(req && req.result); };
    tx.onerror = () => { db.close(); reject(tx.error); };
  });
}

export async function saveDraft(draft) {
  try { await run("readwrite", (s) => s.put(draft, KEY)); return true; } catch { return false; }
}

export async function loadDraft() {
  try { return (await run("readonly", (s) => s.get(KEY))) || null; } catch { return null; }
}

export async function clearDraft() {
  try { await run("readwrite", (s) => s.delete(KEY)); } catch { /* nothing to clear */ }
}
