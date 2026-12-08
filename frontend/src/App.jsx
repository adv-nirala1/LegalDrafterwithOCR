import React, { useCallback, useEffect, useState } from "react";

const DRAFT_TYPE_ORDER = ["bail","abail","wps","wpc","pil","general","second_appeal","condonation","interim","mcc","bail_objection","covering_memo","criminal_revision","crmp","contempt","caveat","affidavit","vakalatnama"];

async function getLocalDrafts() {
  const db = await new Promise((resolve, reject) => {
    const request = indexedDB.open("legal-drafter", 1);
    request.onupgradeneeded = () => {
      const database = request.result;
      if (!database.objectStoreNames.contains("drafts")) {
        const store = database.createObjectStore("drafts", { keyPath: "id" });
        store.createIndex("type", "type", { unique: false });
        store.createIndex("updated", "updated", { unique: false });
      }
      if (!database.objectStoreNames.contains("meta")) database.createObjectStore("meta", { keyPath: "key" });
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error || new Error("Could not read the Legal Drafter library."));
    request.onblocked = () => reject(new Error("The Legal Drafter library is busy in another tab."));
  });
  if (!db.objectStoreNames.contains("drafts")) { db.close(); return []; }
  const drafts = await new Promise((resolve, reject) => {
    const request = db.transaction("drafts", "readonly").objectStore("drafts").getAll();
    request.onsuccess = () => resolve(request.result || []);
    request.onerror = () => reject(request.error || new Error("Could not load saved drafts."));
  });
  db.close();
  return drafts.sort((a, b) => (b.updated || 0) - (a.updated || 0));
}

async function getJson(url) {
  const response = await fetch(url);
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || `Request failed (${response.status})`);
  return data;
}

function dateLabel(value) {
  if (!value) return "-";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString();
}

let proAuthPromise;
function loadProAuth() {
  if (window.PRO) return Promise.resolve(window.PRO);
  if (proAuthPromise) return proAuthPromise;
  proAuthPromise = new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "/legal-drafter/assets/js/pro.js?v=20261206";
    script.onload = () => window.PRO ? resolve(window.PRO) : reject(new Error("Local sign-in loaded without its authentication module. Refresh and retry."));
    script.onerror = () => reject(new Error("Could not load local sign-in. Check that the application files were extracted, then retry."));
    document.head.append(script);
  });
  return proAuthPromise;
}

function NavLink({ href, children, active }) {
  return (
    <a href={href} aria-current={active ? "page" : undefined}
      className={`rounded-lg px-3 py-2 text-sm font-semibold transition ${active ? "bg-[#e95420] text-white" : "text-white/80 hover:bg-white/10 hover:text-white"}`}>
      {children}
    </a>
  );
}

export default function App() {
  const [user, setUser] = useState(undefined);
  const [dashboard, setDashboard] = useState({ cards: {}, recent_documents: [] });
  const [drafts, setDrafts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    setError("");
    try {
      const [overview, localDrafts] = await Promise.all([
        getJson("/api/dashboard"),
        getLocalDrafts(),
      ]);
      setDashboard(overview);
      setDrafts(localDrafts);
    } catch (reason) {
      setError(reason.message || "Could not load the dashboard.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let mounted = true;
    loadProAuth().then(async auth => {
      const signedIn = await auth.gate();
      if (mounted) setUser(signedIn || null);
    }).catch(reason => {
      if (mounted) { setError(reason.message); setUser(null); setLoading(false); }
    });
    return () => { mounted = false; };
  }, []);

  useEffect(() => { if (user) refresh(); }, [user, refresh]);

  if (user === undefined) return <div className="min-h-screen bg-[#2c001e]" aria-live="polite" />;
  if (user === null) return error ? <main className="grid min-h-screen place-items-center bg-[#2c001e] p-6 text-white"><div className="space-y-4 text-center"><p role="alert">{error}</p><button type="button" onClick={() => window.location.reload()} className="rounded-lg bg-[#e95420] px-4 py-2 font-semibold">Retry sign-in</button></div></main> : <div className="min-h-screen bg-[#2c001e]" aria-label="Local sign-in" />;

  const cards = dashboard.cards || {};
  const recentDocuments = dashboard.recent_documents || [];
  const metrics = [
    ["Documents in library", cards.total_documents ?? 0],
    ["Scanned today", cards.todays_scans ?? 0],
    ["Failed OCR", cards.failed_ocr ?? 0],
    ["Pending review", cards.pending_review ?? 0],
    ["Saved drafts", drafts.length],
  ];

  return (
    <div className="min-h-screen bg-[#f3f1ef] font-sans text-[#2c001e]">
      <header className="sticky top-0 z-20 bg-[#2c001e] text-white shadow-lg">
        <div className="mx-auto flex max-w-[1500px] flex-wrap items-center gap-4 px-5 py-3 lg:px-8">
          <a href="/" className="flex items-center gap-2 text-lg font-bold tracking-tight text-white no-underline"><span className="text-2xl text-[#e95420]">LD</span> Legal Drafter</a>
          <nav aria-label="Main navigation" className="flex flex-1 flex-wrap items-center gap-1">
            <NavLink href="/" active>Dashboard</NavLink>
            <NavLink href="/legal-drafter/index.html#all">Library</NavLink>
            <NavLink href="/ocr/">OCR &amp; Tools</NavLink>
            {user.role === "admin" && <NavLink href="/legal-drafter/index.html#admin">Admin</NavLink>}
          </nav>
          <span className="hidden text-xs text-white/75 sm:inline">Signed in as {user.name}</span>
          <button type="button" onClick={() => window.PRO.signOut()} className="rounded-lg border border-white/25 px-3 py-2 text-sm font-semibold hover:bg-white/10">Sign out</button>
        </div>
      </header>

      <main className="mx-auto max-w-[1500px] space-y-6 px-5 py-7 lg:px-8">
        <section className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="mb-1 text-xs font-bold uppercase tracking-[0.18em] text-[#e95420]">Chhattisgarh High Court | Bilaspur</p>
            <h1 className="text-3xl font-bold tracking-tight">Your workspace</h1>
            <p className="mt-2 max-w-2xl text-sm text-[#70676d]">Recent documents, saved legal drafts, and OCR tools in one local workspace.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <a href="/legal-drafter/index.html#all" className="rounded-lg bg-[#e95420] px-4 py-2.5 text-sm font-bold text-white shadow-sm hover:bg-[#d84613]">Open Library</a>
            <a href="/ocr/" className="rounded-lg border border-[#d6d1ce] bg-white px-4 py-2.5 text-sm font-bold text-[#3d2635] hover:border-[#e95420]">Start drafting by OCR</a>
            <button type="button" onClick={refresh} className="rounded-lg border border-[#d6d1ce] bg-white px-4 py-2.5 text-sm font-semibold text-[#3d2635] hover:border-[#e95420]">Refresh</button>
          </div>
        </section>

        {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div>}

        <section aria-label="Dashboard summary" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
          {metrics.map(([label, value]) => (
            <article key={label} className="rounded-xl border border-[#e1dcda] bg-white p-5 shadow-sm">
              <p className="text-xs font-bold uppercase tracking-wide text-[#766d72]">{label}</p>
              <p className="mt-2 text-3xl font-bold text-[#2c001e]">{value}</p>
            </article>
          ))}
        </section>

        <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.3fr)_minmax(360px,1fr)]">
          <section className="overflow-hidden rounded-xl border border-[#e1dcda] bg-white shadow-sm">
            <div className="flex items-center justify-between border-b border-[#ebe7e5] px-5 py-4">
              <div><h2 className="text-lg font-bold">Document Library</h2><p className="mt-1 text-xs text-[#766d72]">Latest OCR uploads, phone scans, and batch documents</p></div>
              <a href="/ocr/" className="text-sm font-bold text-[#c74316] hover:underline">Manage documents</a>
            </div>
            {loading ? <p className="px-5 py-8 text-sm text-[#766d72]">Loading your library...</p> : recentDocuments.length ? (
              <div className="overflow-x-auto"><table className="w-full min-w-[640px] border-collapse text-left text-sm">
                <thead className="bg-[#f8f6f5] text-xs uppercase tracking-wide text-[#766d72]"><tr><th className="px-5 py-3">Document</th><th className="px-4 py-3">Type</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">Added</th></tr></thead>
                <tbody>{recentDocuments.map(document => <tr key={document.id} className="border-t border-[#eeeae8] hover:bg-[#fffaf7]"><td className="px-5 py-3"><span className="font-semibold">{document.name || `Document #${document.id}`}</span><span className="mt-0.5 block text-xs text-[#76676d]">#{document.id}{document.district ? ` | ${document.district}` : ""}</span></td><td className="px-4 py-3 capitalize">{(document.document_type || "document").replaceAll("_", " ")}</td><td className="px-4 py-3"><span className="rounded-full bg-[#f4eee9] px-2.5 py-1 text-xs font-semibold capitalize">{(document.status || "saved").replaceAll("_", " ")}</span></td><td className="px-4 py-3 text-[#766d72]">{dateLabel(document.created_at)}</td></tr>)}</tbody>
              </table></div>
            ) : <div className="px-5 py-10 text-center"><p className="font-semibold">Your document library is empty</p><p className="mt-1 text-sm text-[#766d72]">Upload an ID card or court order from OCR &amp; Tools to get started.</p><a href="/ocr/" className="mt-4 inline-flex rounded-lg bg-[#e95420] px-4 py-2 text-sm font-bold text-white">Go to OCR &amp; Tools</a></div>}
          </section>

          <section className="overflow-hidden rounded-xl border border-[#e1dcda] bg-white shadow-sm">
            <div className="flex items-center justify-between border-b border-[#ebe7e5] px-5 py-4"><div><h2 className="text-lg font-bold">Saved Drafts</h2><p className="mt-1 text-xs text-[#766d72]">Your Legal Drafter Pro library</p></div><a href="/legal-drafter/index.html#all" className="text-sm font-bold text-[#c74316] hover:underline">Open library</a></div>
            {loading ? <p className="px-5 py-8 text-sm text-[#766d72]">Loading saved drafts...</p> : drafts.length ? <ul className="divide-y divide-[#eeeae8]">{drafts.slice(0, 8).map(item => {const index=DRAFT_TYPE_ORDER.indexOf(item.type);return <li key={item.id} className="flex items-start justify-between gap-3 px-5 py-4"><div className="min-w-0"><a className="truncate font-semibold text-[#2c001e] hover:text-[#c74316]" href={`/legal-drafter/index.html#e-${index<0?5:index}-${encodeURIComponent(item.id)}`}>{item.name || "Untitled draft"}</a><p className="mt-1 text-xs text-[#76676d]">{item.type || "Draft"}{item.pname ? ` | ${item.pname}` : ""}{item.ref ? ` | ${item.ref}` : ""}</p></div><span className="shrink-0 text-xs text-[#76676d]">{dateLabel(item.updated)}</span></li>})}</ul> : <div className="px-5 py-10 text-center"><p className="font-semibold">No saved drafts yet</p><p className="mt-1 text-sm text-[#766d72]">Create or open a case in Legal Drafter Pro.</p><a href="/legal-drafter/index.html#all" className="mt-4 inline-flex rounded-lg bg-[#e95420] px-4 py-2 text-sm font-bold text-white">Open Library</a></div>}
          </section>
        </div>
      </main>
      <footer className="mx-auto max-w-[1500px] px-5 pb-6 text-xs text-[#766d72] lg:px-8">Documents stay on this device unless you choose to share or export them. First sign-in creates the local administrator account.</footer>
    </div>
  );
}
