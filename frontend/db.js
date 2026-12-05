// IndexedDB offline store for bootstrap data, sensor traces, and pending Proof-of-Ride queue

const DB_NAME = "saathi_offline_db";
const DB_VERSION = 1;

function openDb() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains("kv")) db.createObjectStore("kv");
      if (!db.objectStoreNames.contains("pending_rides")) {
        db.createObjectStore("pending_rides", { keyPath: "client_ride_id" });
      }
      if (!db.objectStoreNames.contains("traces")) {
        db.createObjectStore("traces", { keyPath: "id", autoIncrement: true });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

export async function saveBootstrap(data) {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction("kv", "readwrite");
    tx.objectStore("kv").put(data, "bootstrap");
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function loadBootstrap() {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction("kv", "readonly");
    const req = tx.objectStore("kv").get("bootstrap");
    req.onsuccess = () => resolve(req.result || null);
    req.onerror = () => reject(req.error);
  });
}

export async function queueOfflineRide(ridePayload) {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction("pending_rides", "readwrite");
    tx.objectStore("pending_rides").put(ridePayload);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function getPendingRides() {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction("pending_rides", "readonly");
    const req = tx.objectStore("pending_rides").getAll();
    req.onsuccess = () => resolve(req.result || []);
    req.onerror = () => reject(req.error);
  });
}

export async function clearPendingRides() {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction("pending_rides", "readwrite");
    tx.objectStore("pending_rides").clear();
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function saveRecordedTrace(trace) {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction("kv", "readwrite");
    tx.objectStore("kv").put(trace, "last_recorded_trace");
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function loadRecordedTrace() {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction("kv", "readonly");
    const req = tx.objectStore("kv").get("last_recorded_trace");
    req.onsuccess = () => resolve(req.result || null);
    req.onerror = () => reject(req.error);
  });
}
