import React, { useEffect, useRef, useState } from "react";
import { QRCodeSVG } from "qrcode.react";

const KIND_OPTIONS = [
  ["BAIL", "Regular Bail (S. 483 BNSS)"],
  ["ABAIL", "Anticipatory Bail (S. 482 BNSS)"],
  ["WPS", "Writ Petition (Service)"],
  ["WPC", "Writ Petition (Civil)"],
];
const KIND_TO_EDITOR = { BAIL: "bail", ABAIL: "abail", WPS: "wps", WPC: "wpc" };

async function requestJson(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || `Request failed (${response.status})`);
  return data;
}

function relationAndAddress(particulars) {
  const relation = particulars.match(/\b(S\/o|W\/o|D\/o)\s+([^,]+)/i);
  const residence = particulars.match(/\bR\/o\s+(.+?)(?:,\s*Dist\.|,\s*State|$)/i);
  return {
    prelation: relation ? relation[1] : "S/o",
    pfather: relation ? relation[2] : "",
    paddr: residence ? residence[1].replace(/^Residence of\s*/i, "") : "",
  };
}

export default function LegalDrafterWorkspace() {
  const iframe = useRef(null);
  const [document, setDocument] = useState(null);
  const [causeTitle, setCauseTitle] = useState(null);
  const [kind, setKind] = useState("BAIL");
  const [causeKind, setCauseKind] = useState("WPS");
  const [qrSession, setQrSession] = useState(null);
  const [scanners, setScanners] = useState([]);
  const [scannerName, setScannerName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [draft, setDraft] = useState(null);

  useEffect(() => {
    let active = true;
    requestJson("/api/scanners")
      .then(data => { if (active) setScanners(data.scanners || []); })
      .catch(reason => { if (active) setError(reason.message); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!qrSession) return undefined;
    let active = true;
    const poll = async () => {
      try {
        const data = await requestJson(`/api/mobile/session/${encodeURIComponent(qrSession.session_id)}`);
        if (!active) return;
        if (data.document) {
          setDocument(data.document);
          setStatus("Mobile scan received and processed.");
          setQrSession(null);
        }
      } catch (reason) {
        if (active) {
          setError(reason.message);
          setQrSession(null);
        }
      }
    };
    poll();
    const timer = window.setInterval(poll, 2500);
    return () => { active = false; window.clearInterval(timer); };
  }, [qrSession]);

  const uploadId = async file => {
    if (!file) return;
    setBusy(true);
    setError("");
    setStatus("Processing ID document locally...");
    try {
      const form = new FormData();
      form.append("file", file);
      const data = await requestJson("/api/upload", { method: "POST", body: form });
      setDocument(data.document);
      setCauseTitle("");
      setStatus("ID document processed. Review the extracted fields before inserting them.");
    } catch (reason) {
      setError(reason.message);
      setStatus("");
    } finally {
      setBusy(false);
    }
  };

  const createQr = async () => {
    setError("");
    try {
      setQrSession(await requestJson("/api/mobile/session?purpose=id_card", { method: "POST" }));
      setStatus("Scan this QR code from a phone on the same local Wi-Fi.");
    } catch (reason) {
      setError(reason.message);
    }
  };

  const scanDocument = async () => {
    setBusy(true);
    setError("");
    setStatus("Waiting for the scanner...");
    try {
      const data = await requestJson("/api/scanner/scan", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scanner_name: scannerName || null, use_ui: true, dpi: 300, purpose: "id_card" }),
      });
      setDocument(data.document);
      setCauseTitle("");
      setStatus("Scanned document processed locally.");
    } catch (reason) {
      setError(reason.message);
      setStatus("");
    } finally {
      setBusy(false);
    }
  };

  const makeCauseTitle = async () => {
    if (!document?.id) {
      setError("Upload or scan an identity document first.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const data = await requestJson("/api/legal/cause-title", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ document_id: document.id, role: causeKind === "BAIL" || causeKind === "ABAIL" ? "APPLICANT" : "PETITIONER" }),
      });
      setCauseTitle(data.cause_title);
      setStatus("Cause title formatted in English. Verify names and particulars before use.");
    } catch (reason) {
      setError(reason.message);
    } finally {
      setBusy(false);
    }
  };

  const importToEditor = (selectedKind, fields) => {
    const target = iframe.current?.contentWindow;
    if (!target) {
      setError("The Legal Drafter editor is not ready yet.");
      return;
    }
    target.postMessage({ type: "LDOCR_IMPORT", kind: KIND_TO_EDITOR[selectedKind] || "wps", fields }, window.location.origin);
    setStatus("Particulars sent to the Legal Drafter editor. Review and save the draft there.");
  };

  const insertCauseTitle = () => {
    if (!document || !causeTitle?.ppart) {
      setError("Generate a cause title from an ID document first.");
      return;
    }
    const relation = relationAndAddress(causeTitle.ppart);
    importToEditor(causeKind, {
      pname: causeTitle.pname || "",
      ...relation,
      page: document.age || "",
      district: causeTitle.district || document.district || "",
      pin: document.pincode || "",
      aff_name: causeTitle.pname || "",
      aff_age: document.age || "",
      aff_rel: relation.prelation,
    });
  };

  const draftFromOrder = async file => {
    if (!file) return;
    setBusy(true);
    setError("");
    setStatus("Reading the order and preparing a draft locally...");
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("kind", kind);
      form.append("use_ollama", "true");
      if (document?.id) form.append("id_card_document_id", String(document.id));
      const data = await requestJson("/api/legal/upload-and-draft", { method: "POST", body: form });
      setDraft(data.draft);
      setStatus("Draft generated. Review the source and verify every legal assertion before insertion.");
    } catch (reason) {
      setError(reason.message);
      setStatus("");
    } finally {
      setBusy(false);
    }
  };

  const insertDraft = () => {
    if (!draft) return;
    const person = relationAndAddress(draft.ppart || "");
    const age = (draft.ppart || "").match(/aged about\s+(\S+)/i);
    const selectedKind = KIND_TO_EDITOR[draft.kind] ? draft.kind : kind;
    importToEditor(selectedKind, {
      pname: draft.pname || "",
      ...person,
      page: age ? age[1] : "",
      district: draft.district || "",
      resp: draft.resp || "",
      counsel: draft.counsel || "",
      place: draft.place || "BILASPUR",
      date: draft.date || "",
      crime_no: draft.crimeNo || "",
      ps: (draft.ps || "").replace(/^P\.S\.\s*/i, ""),
      ps_addr: (draft.ps || "").replace(/^P\.S\.\s*/i, ""),
      sections: draft.offence || "",
      sess_ba_no: draft.baNo || "",
      arrest_date: draft.arrestDate || "",
      fir_date: draft.firDate || "",
      order_txt: draft.orderTxt || "",
      brief: draft.brief || "",
      synopsis: draft.synopsis || "",
      events: draft.events || "",
      facts_txt: draft.facts || "",
      story: draft.facts || "",
      grounds_txt: draft.grounds || "",
      relief_txt: draft.reliefs || "",
      prev_det: draft.prev || "",
      aff_name: draft.pname || "",
      aff_age: age ? age[1] : "",
      aff_rel: person.prelation || "S/o",
    });
  };

  return (
    <section className="grid min-h-[78vh] gap-3 xl:grid-cols-[340px_minmax(0,1fr)]">
      <aside className="space-y-3 overflow-y-auto rounded-xl border bg-white p-4">
        <div>
          <h2 className="text-lg font-bold text-[#2c1e35]">OCR drafting sidebar</h2>
          <p className="text-xs text-slate-500">Uploads, mobile scans, and local scanners stay in this window.</p>
        </div>
        <section className="space-y-2 border-t pt-3">
          <h3 className="font-semibold">ID Card to Cause Title</h3>
          <input type="file" accept=".pdf,.jpg,.jpeg,.png,.webp,.bmp,.tif,.tiff" disabled={busy} onChange={event => uploadId(event.target.files?.[0])} />
          <div className="flex gap-2">
            <button type="button" className="rounded bg-slate-100 px-3 py-2 text-sm" onClick={createQr}>Mobile QR</button>
            <select className="min-w-0 flex-1 rounded border px-2 text-sm" value={scannerName} onChange={event => setScannerName(event.target.value)}>
              <option value="">Default scanner</option>
              {scanners.map(scanner => <option key={scanner.name} value={scanner.name}>{scanner.name}</option>)}
            </select>
            <button type="button" className="rounded bg-slate-100 px-3 py-2 text-sm" disabled={busy} onClick={scanDocument}>Scan</button>
          </div>
          {qrSession && <div className="space-y-2 rounded border p-2 text-center"><QRCodeSVG value={qrSession.url} size={144} /><div className="break-all text-xs">{qrSession.url}</div></div>}
          {document && <div className="rounded bg-slate-50 p-2 text-xs"><strong>{document.document_type || "Document"}</strong>: {document.name || "Name not detected"}{document.district ? ` - ${document.district}` : ""}</div>}
          <div className="flex gap-2">
            <select className="min-w-0 flex-1 rounded border px-2 py-2 text-sm" value={causeKind} onChange={event => setCauseKind(event.target.value)}>
              {KIND_OPTIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
            <button type="button" className="rounded bg-[#e95420] px-3 py-2 text-sm font-bold text-white" disabled={busy || !document} onClick={makeCauseTitle}>Format</button>
          </div>
          {causeTitle?.ppart && <><textarea className="w-full rounded border p-2 text-xs" rows={4} value={causeTitle.ppart} readOnly /><button type="button" className="w-full rounded bg-[#2c1e35] px-3 py-2 text-sm font-bold text-white" onClick={insertCauseTitle}>Insert Cause Title & Affidavit</button></>}
        </section>
        <section className="space-y-2 border-t pt-3">
          <h3 className="font-semibold">Bail / Impugned Order to Draft</h3>
          <select className="w-full rounded border px-2 py-2 text-sm" value={kind} onChange={event => setKind(event.target.value)}>
            {KIND_OPTIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
          <input type="file" accept=".pdf,.jpg,.jpeg,.png,.webp,.bmp,.tif,.tiff" disabled={busy} onChange={event => draftFromOrder(event.target.files?.[0])} />
          <p className="text-xs text-slate-500">Hindi/English order extraction uses local OCR. Local Ollama is used only when available.</p>
          {draft && <button type="button" className="w-full rounded bg-[#2c1e35] px-3 py-2 text-sm font-bold text-white" onClick={insertDraft}>Send generated draft to editor</button>}
        </section>
        {status && <p role="status" className="text-xs text-emerald-700">{status}</p>}
        {error && <p role="alert" className="rounded bg-red-50 p-2 text-xs text-red-700">{error}</p>}
      </aside>
      <div className="min-h-[78vh] overflow-hidden rounded-xl border bg-white">
        <iframe ref={iframe} title="Legal Drafter Pro editor, library, cases, rules, and ribbon" src="/legal-drafter/index.html" className="h-[78vh] min-h-[680px] w-full border-0" />
      </div>
    </section>
  );
}
