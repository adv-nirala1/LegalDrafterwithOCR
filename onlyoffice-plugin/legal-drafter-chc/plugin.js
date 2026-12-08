(function (window) {
  const API = "http://127.0.0.1:8000";
  const $ = id => document.getElementById(id);

  function say(txt, isErr) {
    const el = $("msg");
    el.style.color = isErr ? "#b91c1c" : "#15803d";
    el.textContent = txt;
  }

  async function loadIds() {
    try {
      const res = await fetch(API + "/api/documents?limit=100");
      const data = await res.json();
      const docs = (data.documents || []).filter(d => d.name);
      $("idSelect").innerHTML = docs.length
        ? docs.map(d => `<option value="${d.id}">#${d.id} ${d.name} (${d.document_type})</option>`).join("")
        : '<option value="">No scanned IDs yet — scan in LegalDrafterOCR</option>';
    } catch (e) {
      say("Start LegalDrafterOCR server on port 8000 first.", true);
    }
  }

  function insertParagraphs(lines) {
    window.Asc.scope.lines = lines;
    window.Asc.plugin.callCommand(function () {
      var oDoc = Api.GetDocument();
      var arr = Asc.scope.lines || [];
      var paras = [];
      for (var i = 0; i < arr.length; i++) {
        var p = Api.CreateParagraph();
        p.SetSpacingLine(360, "auto");
        p.SetJc("both");
        var r = p.AddText(String(arr[i]));
        r.SetFontFamily("Times New Roman");
        r.SetFontSize(28); // 14pt
        paras.push(p);
      }
      oDoc.InsertContent(paras);
    }, false);
  }

  window.Asc.plugin.init = function () {
    loadIds();
    $("btnRefresh").onclick = loadIds;

    $("btnInsertId").onclick = async function () {
      const id = $("idSelect").value;
      if (!id) return say("Select an ID card first.", true);
      try {
        const res = await fetch(API + "/api/legal/cause-title", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ document_id: +id, role: $("roleSelect").value })
        });
        const data = await res.json();
        const ct = data.cause_title;
        insertParagraphs([
          ct.district ? ("DISTRICT : " + ct.district.toUpperCase()) : "",
          ct.role + " : " + ct.ppart,
          "VERSUS",
          "RESPONDENTS / NON-APPLICANT : State of Chhattisgarh"
        ].filter(Boolean));
        say("Cause title inserted.");
      } catch (e) {
        say("Failed: " + e.message, true);
      }
    };

    $("btnDraftOrder").onclick = async function () {
      const f = $("orderFile").files[0];
      if (!f) return say("Choose an order PDF or image first.", true);
      say("Running OCR & drafting...");
      const fd = new FormData();
      fd.append("file", f);
      fd.append("kind", $("draftKind").value);
      if ($("idSelect").value) fd.append("id_card_document_id", $("idSelect").value);
      try {
        const res = await fetch(API + "/api/legal/upload-and-draft", { method: "POST", body: fd });
        const data = await res.json();
        const d = data.draft;
        const lines = [
          "IN THE HON'BLE HIGH COURT OF CHHATTISGARH AT BILASPUR",
          "DISTRICT : " + (d.district || "").toUpperCase(),
          (d.kind === "BAIL" || d.kind === "ABAIL" ? "APPLICANT : " : "PETITIONER : ") + (d.ppart || d.pname),
          "VERSUS",
          "OPPOSITE PARTY : " + (d.resp || "State of Chhattisgarh"),
          "SYNOPSIS",
          d.synopsis || "",
          "FACTS",
          ...(d.facts || "").split("\n").filter(Boolean),
          "GROUNDS",
          ...(d.grounds || "").split("\n").filter(Boolean),
          "PRAYER / RELIEFS",
          ...(d.reliefs || "").split("\n").filter(Boolean)
        ];
        insertParagraphs(lines);
        say("Draft inserted into document!");
      } catch (e) {
        say("Draft failed: " + e.message, true);
      }
    };

    $("btnFormat").onclick = function () {
      window.Asc.plugin.callCommand(function () {
        var oDoc = Api.GetDocument();
        var oSec = oDoc.GetFinalSection();
        oSec.SetPageSize(12240, 20160); // 8.5 x 14 in (Legal)
        oSec.SetPageMargins(2880, 2880, 1440, 1440); // Left 2", Top 2", Right 1", Bottom 1"
      }, false);
      say("Applied CHC Legal page & 2-inch margins.");
    };
  };

  window.Asc.plugin.button = function () {
    this.executeCommand("close", "");
  };
})(window);
