(() => {
  const wrap = document.querySelector(".converter-wrap");
  if (!wrap) return;

  const bankSlug = wrap.dataset.bankSlug || "auto";
  const lang = wrap.dataset.lang || "en";
  const $ = (id) => document.getElementById(id);

  let currentConversion = null;
  let pendingFiles = null;

  function showToast(msg) {
    const el = $("toast");
    if (!el) return;
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(window._sfToast);
    window._sfToast = setTimeout(() => el.classList.add("hidden"), 3500);
  }

  function escapeHtml(s) {
    return String(s ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function fmtMoney(val, currency) {
    if (val === null || val === undefined || val === "") return "—";
    const num = Number(val);
    if (currency === "VND") return `${Math.round(num).toLocaleString("vi-VN")}đ`;
    const sym = currency === "EUR" ? "€" : currency === "GBP" ? "£" : "$";
    return `${sym}${num.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  }

  function setLoading(loading, text) {
    const prog = $("uploadProgress");
    if (text) $("uploadProgressText").textContent = text;
    prog.classList.toggle("hidden", !loading);
  }

  async function uploadFiles(fileList, password = null) {
    if (!fileList || !fileList.length) return;
    pendingFiles = fileList;
    const fd = new FormData();
    for (const f of fileList) fd.append("files", f);
    fd.append("bank_slug", bankSlug);
    fd.append("force_ai_ocr", $("forceAiOcrCheckbox").checked ? "true" : "false");
    if (password) fd.append("password", password);

    setLoading(
      true,
      lang === "vi"
        ? `Đang xử lý ${fileList.length} file PDF & kiểm tra khớp số dư...`
        : `Parsing ${fileList.length} PDF file(s) & verifying running balances...`
    );

    try {
      const res = await fetch("/api/convert", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) {
        if (res.status === 422 && data.detail && (data.detail.code === "PASSWORD_REQUIRED" || data.detail.code === "INVALID_PASSWORD")) {
          $("pdfPasswordModal").classList.remove("hidden");
          $("pdfPasswordInput").focus();
          if (data.detail.code === "INVALID_PASSWORD") showToast(data.detail.message);
          return;
        }
        if (res.status === 402) {
          showToast(data.detail || "Page quota exceeded — please upgrade!");
          return;
        }
        throw new Error(typeof data.detail === "string" ? data.detail : "Conversion failed");
      }

      $("pdfPasswordModal").classList.add("hidden");
      $("pdfPasswordInput").value = "";
      pendingFiles = null;
      renderWorkbench(data.conversion);
      if (data.remaining_pages !== undefined) {
        const pill = $("navQuotaPill");
        if (pill) pill.innerHTML = `<strong>${data.remaining_pages}</strong> ${lang === "vi" ? "trang còn lại" : "pages left"}`;
      }
      showToast(lang === "vi" ? "✅ Chuyển đổi & đối soát hoàn tất!" : "✅ Conversion & balance verification complete!");
    } catch (err) {
      showToast(`❌ ${err.message}`);
    } finally {
      setLoading(false);
    }
  }

  async function runSample(sampleType) {
    setLoading(
      true,
      lang === "vi" ? "Đang tạo & bóc tách file PDF sao kê mẫu thật..." : "Generating & parsing real sample PDF statement..."
    );
    try {
      const res = await fetch("/api/convert/sample", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sample_type: sampleType, bank_slug: bankSlug }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Sample error");
      renderWorkbench(data.conversion);
      showToast(lang === "vi" ? "✅ Đã tải xong sao kê mẫu thật — thử sửa ô hoặc xuất Excel!" : "✅ Loaded real sample PDF — edit any cell or export Excel!");
    } catch (err) {
      showToast(`❌ ${err.message}`);
    } finally {
      setLoading(false);
    }
  }

  function renderWorkbench(conv) {
    currentConversion = conv;
    const sum = conv.summary || {};
    const cur = conv.currency || "USD";

    $("workbenchSection").classList.remove("hidden");
    $("wbBankName").textContent = conv.bank_name || "Bank Statement";
    $("wbCurrency").textContent = cur;
    $("wbPages").textContent = `${conv.pages_count} ${lang === "vi" ? "trang" : "page(s)"}`;
    $("wbEngine").textContent = conv.parser_engine || "hybrid";

    const badge = $("wbReconBadge");
    if ((sum.mismatched_rows || 0) === 0 && (sum.checked_rows || 0) > 0) {
      badge.className = "recon-badge recon-ok";
      badge.textContent =
        lang === "vi"
          ? `✓ Khớp số dư 100% (${sum.verified_rows}/${sum.checked_rows} dòng)`
          : `✓ 100% Balance Verified (${sum.verified_rows}/${sum.checked_rows} rows)`;
    } else if ((sum.mismatched_rows || 0) > 0) {
      badge.className = "recon-badge recon-warn";
      badge.textContent =
        lang === "vi"
          ? `⚠️ ${sum.mismatched_rows} dòng lệch số dư (${sum.reconciliation_score}%)`
          : `⚠️ ${sum.mismatched_rows} row(s) need review (${sum.reconciliation_score}%)`;
    } else {
      badge.className = "recon-badge recon-ok";
      badge.textContent = `${sum.transactions_count || 0} rows extracted`;
    }

    const warnBox = $("wbWarningBox");
    if (sum.warning) {
      warnBox.textContent = sum.warning;
      warnBox.classList.remove("hidden");
    } else {
      warnBox.classList.add("hidden");
    }

    $("kpiOpening").textContent = fmtMoney(sum.opening_balance, cur);
    $("kpiCredit").textContent = fmtMoney(sum.total_credit, cur);
    $("kpiDebit").textContent = fmtMoney(sum.total_debit, cur);
    $("kpiNet").textContent = fmtMoney(sum.net_cashflow, cur);
    $("kpiClosing").textContent = fmtMoney(sum.closing_balance, cur);

    // Export URLs
    const cid = conv.id;
    $("expXlsx").href = `/api/conversions/${cid}/export?format=xlsx`;
    $("expCsv").href = `/api/conversions/${cid}/export?format=csv`;
    $("expQbo").href = `/api/conversions/${cid}/export?format=quickbooks`;
    $("expXero").href = `/api/conversions/${cid}/export?format=xero`;
    $("expMisa").href = `/api/conversions/${cid}/export?format=misa`;

    // Category filter dropdown
    const cats = [...new Set((conv.transactions || []).map((t) => t.category).filter(Boolean))];
    const prevCat = $("wbCategoryFilter").value;
    $("wbCategoryFilter").innerHTML =
      `<option value="all">${lang === "vi" ? "Tất cả danh mục" : "All Categories"}</option>` +
      cats.map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join("");
    if (cats.includes(prevCat)) $("wbCategoryFilter").value = prevCat;

    renderTableRows();
    renderCategoryBars(sum.category_breakdown || [], cur);

    $("workbenchSection").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function renderTableRows() {
    if (!currentConversion) return;
    const txs = currentConversion.transactions || [];
    const cur = currentConversion.currency || "USD";
    const q = ($("wbSearchInput").value || "").trim().toLowerCase();
    const cat = $("wbCategoryFilter").value;
    const mismatchOnly = $("wbMismatchOnly").checked;

    const filtered = txs.filter((r) => {
      if (cat !== "all" && r.category !== cat) return false;
      if (mismatchOnly && r.reconciliation !== "mismatch") return false;
      if (q && !`${r.date} ${r.description} ${r.category}`.toLowerCase().includes(q)) return false;
      return true;
    });

    const tbody = $("wbTableBody");
    if (!filtered.length) {
      tbody.innerHTML = `<tr><td colspan="9" class="empty-cell">${lang === "vi" ? "Không có dòng giao dịch phù hợp." : "No matching transactions."}</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered
      .map((r) => {
        const isMis = r.reconciliation === "mismatch";
        const statusHtml = isMis
          ? `<span class="recon-badge recon-warn" title="Expected ${r.expected_balance}">⚠️ Δ ${fmtMoney(r.balance_delta, cur)}</span>`
          : r.reconciliation === "verified"
          ? `<span class="recon-badge recon-ok">✓ ${lang === "vi" ? "Khớp" : "OK"}</span>`
          : `<span class="muted">—</span>`;
        return `
          <tr class="${isMis ? "row-mismatch" : ""}" data-row-id="${r.row_id}">
            <td class="num muted">${r.row_id}</td>
            <td><input class="cell-input num" data-field="date" value="${escapeHtml(r.date)}" /></td>
            <td><input class="cell-input" data-field="description" value="${escapeHtml(r.description)}" /></td>
            <td><input class="cell-input cell-num" data-field="credit" type="number" step="any" value="${r.credit || 0}" /></td>
            <td><input class="cell-input cell-num" data-field="debit" type="number" step="any" value="${r.debit || 0}" /></td>
            <td><input class="cell-input cell-num" data-field="balance" type="number" step="any" value="${r.balance === null ? "" : r.balance}" /></td>
            <td><input class="cell-input" data-field="category" value="${escapeHtml(r.category)}" /></td>
            <td>${statusHtml}</td>
            <td><button type="button" class="btn btn-xs btn-danger-outline del-row-btn" title="Delete row">✕</button></td>
          </tr>
        `;
      })
      .join("");
  }

  function renderCategoryBars(items, cur) {
    const el = $("wbCategoryBars");
    if (!items.length) {
      el.innerHTML = `<div class="muted">—</div>`;
      return;
    }
    const maxAmt = Math.max(1, ...items.map((i) => Math.max(i.credit || 0, i.debit || 0)));
    el.innerHTML = items
      .map((i) => {
        const primaryAmt = (i.debit || 0) >= (i.credit || 0) ? i.debit : i.credit;
        const pct = Math.max(6, Math.round((primaryAmt / maxAmt) * 100));
        const isIn = (i.credit || 0) > (i.debit || 0);
        return `
          <div class="cat-item">
            <div style="display:flex;justify-content:space-between;gap:8px;font-size:12.5px;">
              <strong>${escapeHtml(i.category)}</strong>
              <span class="num" style="color:${isIn ? "#059669" : "#0f172a"}">${isIn ? "+" : "-"}${fmtMoney(primaryAmt, cur)}</span>
            </div>
            <div class="cat-bar-track"><div class="cat-bar-fill" style="width:${pct}%;background:${isIn ? "#059669" : "#2563eb"}"></div></div>
          </div>
        `;
      })
      .join("");
  }

  // Inline edits update local state immediately
  $("wbTableBody").addEventListener("change", (e) => {
    const input = e.target.closest(".cell-input");
    if (!input || !currentConversion) return;
    const rowId = Number(input.closest("tr").dataset.rowId);
    const field = input.dataset.field;
    const row = currentConversion.transactions.find((t) => t.row_id === rowId);
    if (!row) return;
    if (field === "credit" || field === "debit") {
      row[field] = Number(input.value || 0);
    } else if (field === "balance") {
      row.balance = input.value === "" ? null : Number(input.value);
    } else {
      row[field] = input.value;
    }
  });

  async function persistAndReconcile(toastMsg) {
    if (!currentConversion) return;
    const res = await fetch(`/api/conversions/${currentConversion.id}/transactions`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ transactions: currentConversion.transactions }),
    });
    const data = await res.json();
    if (res.ok) {
      renderWorkbench(data.conversion);
      showToast(toastMsg || (lang === "vi" ? "✅ Đã cập nhật & đối soát lại số dư!" : "✅ Edits saved & balance re-verified!"));
    }
  }

  // Delete single row inline
  $("wbTableBody").addEventListener("click", (e) => {
    const del = e.target.closest(".del-row-btn");
    if (!del || !currentConversion) return;
    const rowId = Number(del.closest("tr").dataset.rowId);
    currentConversion.transactions = currentConversion.transactions.filter((t) => t.row_id !== rowId);
    renderTableRows();
    showToast(lang === "vi" ? "Đã xóa dòng — bấm 'Tính lại đối soát' để cập nhật." : "Row removed — click 'Re-Verify Edits' to update.");
  });

  // Add new blank row inline
  $("wbAddRowBtn").addEventListener("click", () => {
    if (!currentConversion) return;
    const txs = currentConversion.transactions || [];
    const nextId = txs.length ? Math.max(...txs.map((t) => t.row_id)) + 1 : 1;
    const lastDate = txs.length ? txs[txs.length - 1].date : new Date().toISOString().slice(0, 10);
    txs.push({
      row_id: nextId,
      date: lastDate,
      description: "",
      reference: "",
      credit: 0,
      debit: 0,
      balance: null,
      category: "Operating Expense",
      reconciliation: "unverified",
    });
    renderTableRows();
  });

  // Swap Credit & Debit columns 1-click
  $("wbSwapColsBtn").addEventListener("click", async () => {
    if (!currentConversion) return;
    currentConversion.transactions.forEach((r) => {
      const tmp = r.credit;
      r.credit = r.debit;
      r.debit = tmp;
    });
    await persistAndReconcile(lang === "vi" ? "⇄ Đã đảo cột Thu/Chi & đối soát lại!" : "⇄ Swapped Debit/Credit & re-verified!");
  });

  // Copy TSV table directly for Google Sheets / Excel paste
  $("wbCopyTableBtn").addEventListener("click", async () => {
    if (!currentConversion) return;
    const lines = ["Date\tDescription\tCredit\tDebit\tBalance\tCategory"];
    for (const r of currentConversion.transactions || []) {
      lines.push(
        [r.date, String(r.description || "").replace(/\t/g, " "), r.credit || 0, r.debit || 0, r.balance ?? "", r.category || ""].join("\t")
      );
    }
    await navigator.clipboard.writeText(lines.join("\n"));
    showToast(lang === "vi" ? "📋 Đã copy bảng — bấm Ctrl+V vào Excel / Google Sheets!" : "📋 Table copied — paste directly into Excel or Google Sheets!");
  });

  // Save inline edits & re-run mathematical balance reconciliation
  $("wbSaveEditsBtn").addEventListener("click", () => persistAndReconcile());

  // Privacy 1-click purge
  $("wbPurgeBtn").addEventListener("click", async () => {
    if (!currentConversion) return;
    await fetch(`/api/conversions/${currentConversion.id}`, { method: "DELETE" });
    currentConversion = null;
    $("workbenchSection").classList.add("hidden");
    showToast(lang === "vi" ? "🔒 Đã xóa vĩnh viễn dữ liệu sao kê khỏi máy chủ!" : "🔒 Statement data permanently purged from server!");
  });

  // Dropzone wiring
  const dz = $("dropzone");
  const fileInput = $("pdfFileInput");
  $("selectFileBtn").addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", () => {
    if (fileInput.files.length) uploadFiles(fileInput.files);
    fileInput.value = "";
  });
  ["dragenter", "dragover"].forEach((ev) =>
    dz.addEventListener(ev, (e) => {
      e.preventDefault();
      dz.classList.add("dragover");
    })
  );
  ["dragleave", "drop"].forEach((ev) =>
    dz.addEventListener(ev, (e) => {
      e.preventDefault();
      dz.classList.remove("dragover");
    })
  );
  dz.addEventListener("drop", (e) => {
    if (e.dataTransfer.files.length) uploadFiles(e.dataTransfer.files);
  });

  // Password modal
  $("pdfPasswordForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const pwd = $("pdfPasswordInput").value;
    if (pendingFiles && pwd) uploadFiles(pendingFiles, pwd);
  });
  $("cancelPwdBtn").addEventListener("click", () => {
    $("pdfPasswordModal").classList.add("hidden");
    pendingFiles = null;
  });

  // Sample buttons & filters
  document.querySelectorAll(".sample-btn").forEach((btn) => {
    btn.addEventListener("click", () => runSample(btn.dataset.sample));
  });
  $("wbSearchInput").addEventListener("input", renderTableRows);
  $("wbCategoryFilter").addEventListener("change", renderTableRows);
  $("wbMismatchOnly").addEventListener("change", renderTableRows);
})();
