const menuButton = document.getElementById("menuButton");
const sidebar = document.getElementById("sidebar");
if (menuButton) menuButton.addEventListener("click", () => sidebar.classList.toggle("open"));

const shareWhatsapp = document.getElementById("shareWhatsapp");
if (shareWhatsapp) {
  shareWhatsapp.addEventListener("click", () => {
    const message = `Open the Smart Student Analytics app: ${window.location.origin}/login`;
    window.open(`https://wa.me/?text=${encodeURIComponent(message)}`, "_blank", "noopener,noreferrer");
  });
}

const chartColors = ["#6879df","#8b70d8","#25b99a","#e5ae5b","#e56581"];
Chart.defaults.font.family = "Inter, Arial";
Chart.defaults.color = "#7c8599";

const predictionForm = document.getElementById("predictionForm");
if (predictionForm) {
  let currentReport = null;
  predictionForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const errorBox = document.getElementById("formError");
    errorBox.textContent = "";
    const submitButton = predictionForm.querySelector("button[type='submit']");
    submitButton.disabled = true;
    submitButton.textContent = "Analysing...";
    const formData = Object.fromEntries(new FormData(predictionForm).entries());
    try {
      const response = await fetch("/api/predict", {
        method: "POST",
        headers: {"Content-Type":"application/json"},
        body: JSON.stringify(formData)
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Unable to predict");
      currentReport = {
        student: data.student,
        prediction: data.prediction,
        confidence: data.confidence,
        factors: data.factors,
        suggestions: data.suggestions
      };
      document.getElementById("emptyResult").hidden = true;
      document.getElementById("predictionResult").hidden = false;
      document.getElementById("predictionCategory").textContent = data.prediction;
      document.getElementById("confidenceValue").textContent = data.confidence + "%";
      setTimeout(() => document.getElementById("confidenceBar").style.width = data.confidence + "%", 50);
      document.getElementById("factorList").innerHTML = data.factors.map(x => `<li>${escapeHtml(x)}</li>`).join("");
      document.getElementById("suggestionList").innerHTML = data.suggestions.map(x => `<li>${escapeHtml(x)}</li>`).join("");
    } catch (error) {
      errorBox.textContent = error.message;
    } finally {
      submitButton.disabled = false;
      submitButton.innerHTML = "Analyse & predict <span>→</span>";
    }
  });

  document.getElementById("downloadReport").addEventListener("click", async (event) => {
    if (!currentReport) return;
    const button = event.currentTarget;
    const errorBox = document.getElementById("reportError");
    const originalText = button.textContent;
    errorBox.textContent = "";
    button.disabled = true;
    button.textContent = "Creating PDF...";
    try {
      const response = await fetch("/api/report", {
        method: "POST",
        headers: {"Content-Type":"application/json"},
        body: JSON.stringify(currentReport)
      });
      if (!response.ok) {
        const result = await response.json();
        throw new Error(result.error || "Unable to create report");
      }
      const pdf = await response.blob();
      const url = URL.createObjectURL(pdf);
      const link = document.createElement("a");
      const safeId = currentReport.student.student_id.replace(/[^A-Za-z0-9._-]/g, "_") || "student";
      link.href = url;
      link.download = `${safeId}_prediction_report.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      errorBox.textContent = error.message;
    } finally {
      button.disabled = false;
      button.textContent = originalText;
    }
  });
}

function escapeHtml(value) {
  const div = document.createElement("div");
  div.textContent = value;
  return div.innerHTML;
}

async function loadOverview() {
  const distributionCanvas = document.getElementById("overviewDistribution");
  if (!distributionCanvas) return;
  try {
    const response = await fetch("/api/analytics");
    if (!response.ok) return;
    const data = await response.json();
    document.getElementById("overviewStudentCount").textContent = data.summary.students;
    document.getElementById("overviewAverageMarks").textContent = data.summary.average_marks + "%";
    document.getElementById("overviewAttendance").textContent = data.summary.average_attendance + "%";
    document.getElementById("overviewAtRisk").textContent = data.summary.at_risk;

    const counts = data.summary.category_counts || data.distribution;
    const positive = (counts["Excellent Performance"] || 0) + (counts["Good Performance"] || 0);
    const positiveRate = data.summary.students ? Math.round(positive / data.summary.students * 100) : 0;
    document.getElementById("overviewSuccessRate").textContent = positiveRate + "%";
    document.getElementById("overviewRiskPercent").textContent =
      data.summary.students ? Math.round(data.summary.at_risk / data.summary.students * 100) + "%" : "0%";
    const riskRing = document.querySelector(".risk-ring");
    if (riskRing) {
      const riskPercent = data.summary.students ? data.summary.at_risk / data.summary.students * 100 : 0;
      riskRing.setAttribute("aria-label", `${Math.round(riskPercent)} percent at risk`);
      riskRing.style.background =
        `radial-gradient(circle,#fff 56%,transparent 57%),conic-gradient(#e56581 0 ${riskPercent}%,#edf0f7 ${riskPercent}% 100%)`;
    }

    const categories = ["Excellent Performance","Good Performance","Average Performance","Needs Improvement","At Academic Risk"];
    new Chart(distributionCanvas, {
      type:"doughnut",
      data:{labels:categories,datasets:[{data:categories.map(category => counts[category] || 0),backgroundColor:["#25b99a","#6879df","#e5ae5b","#d68650","#e56581"],borderWidth:5,borderColor:"#fff",hoverOffset:8}]},
      options:{responsive:true,maintainAspectRatio:false,cutout:"72%",plugins:{legend:{position:"bottom",labels:{boxWidth:9,boxHeight:9,padding:12,font:{size:10}}}}}
    });

    const trendCanvas = document.getElementById("overviewTrend");
    const grouped = {};
    data.study_hours.forEach(item => {
      const hour = String(Math.round(item.hours));
      grouped[hour] = grouped[hour] || [];
      grouped[hour].push(item.marks);
    });
    const labels = Object.keys(grouped).sort((a,b) => Number(a)-Number(b)).map(hour => hour + "h");
    const values = Object.keys(grouped).sort((a,b) => Number(a)-Number(b)).map(hour => {
      return Number((grouped[hour].reduce((sum, value) => sum + value, 0) / grouped[hour].length).toFixed(1));
    });
    new Chart(trendCanvas, {
      type:"line",
      data:{labels,datasets:[{label:"Average marks",data:values,borderColor:"#7568d8",backgroundColor:"rgba(117,104,216,.12)",fill:true,tension:.42,borderWidth:3,pointRadius:4,pointBackgroundColor:"#7568d8",pointBorderColor:"#fff",pointBorderWidth:2}]},
      options:{responsive:true,maintainAspectRatio:false,scales:{y:{beginAtZero:false,min:30,max:100,grid:{color:"#eff2f7"},ticks:{callback:value => value + "%"}},x:{grid:{display:false}}},plugins:{legend:{display:false}}}
    });
  } catch (error) {
    console.error("Overview analytics unavailable", error);
  }
}

async function loadAnalytics() {
  const canvas = document.getElementById("distributionChart");
  if (!canvas) return;
  const response = await fetch("/api/analytics");
  const data = await response.json();
  document.getElementById("studentCount").textContent = data.summary.students;
  document.getElementById("averageMarks").textContent = data.summary.average_marks + "%";
  document.getElementById("averageAttendance").textContent = data.summary.average_attendance + "%";
  document.getElementById("atRiskCount").textContent = data.summary.at_risk;
  document.getElementById("assignmentCompletion").textContent =
    data.summary.average_assignments_completed + " / 10";

  const categoryGrid = document.getElementById("performanceCategoryGrid");
  const categoryStyles = {
    "Excellent Performance": "excellent",
    "Good Performance": "good",
    "Average Performance": "average",
    "Needs Improvement": "needs",
    "At Academic Risk": "risk"
  };
  if (categoryGrid) {
    categoryGrid.innerHTML = Object.keys(categoryStyles).map(category => {
      const count = data.summary.category_counts[category] || 0;
      return `<div class="performance-category-card ${categoryStyles[category]}">
        <span>${escapeHtml(category)}</span>
        <strong>${count}</strong>
      </div>`;
    }).join("");
  }

  const categories = Object.keys(data.distribution);
  new Chart(canvas, {type:"pie",data:{labels:categories,datasets:[{data:categories.map(x=>data.distribution[x]),backgroundColor:chartColors,borderWidth:3,borderColor:"#fff"}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{position:"bottom",labels:{boxWidth:9,font:{size:10}}}}}});
  new Chart(document.getElementById("scatterChart"), {type:"scatter",data:{datasets:[{label:"Students",data:data.attendance_marks.map(x=>({x:x.x,y:x.y})),backgroundColor:"#6f7edc",pointRadius:4}]},options:{responsive:true,maintainAspectRatio:false,scales:{x:{title:{display:true,text:"Attendance (%)"}},y:{title:{display:true,text:"Internal marks"}}}}});
  new Chart(document.getElementById("subjectChart"), {
    type:"bar",
    data:{
      labels:data.subjects.map(x=>x.subject),
      datasets:[{
        label:"Average marks",
        data:data.subjects.map(x=>x.average),
        backgroundColor:data.subjects.map(x=>x.average < 60 ? "#e56581" : x.average < 70 ? "#e5ae5b" : "#787bd8"),
        borderRadius:5
      }]
    },
    options:{
      indexAxis:"y",
      responsive:true,
      maintainAspectRatio:false,
      scales:{
        x:{beginAtZero:true,max:100,grid:{color:"#f0f2f7"}},
        y:{ticks:{font:{size:9},autoSkip:false},grid:{display:false}}
      },
      plugins:{legend:{display:false}}
    }
  });
  const grouped = {};
  data.study_hours.forEach(x => {const key=String(Math.round(x.hours)); if(!grouped[key]) grouped[key]=[]; grouped[key].push(x.marks)});
  const hours = Object.keys(grouped).sort((a,b)=>a-b);
  new Chart(document.getElementById("studyChart"), {type:"line",data:{labels:hours.map(x=>x+" hr"),datasets:[{label:"Average marks",data:hours.map(x=>grouped[x].reduce((a,b)=>a+b,0)/grouped[x].length),borderColor:"#7d68d3",backgroundColor:"rgba(125,104,211,.12)",fill:true,tension:.35}]},options:{responsive:true,maintainAspectRatio:false,scales:{y:{beginAtZero:true,max:100}}}});
  const risk = data.summary.at_risk;
  new Chart(document.getElementById("riskChart"), {type:"doughnut",data:{labels:["At risk","Other"],datasets:[{data:[risk,data.summary.students-risk],backgroundColor:["#e56581","#edf0f7"],borderWidth:0}]},options:{responsive:true,maintainAspectRatio:false,cutout:"72%",plugins:{legend:{position:"bottom",labels:{boxWidth:9,font:{size:10}}}}}});

  const metricsResponse = await fetch("/api/model-metrics");
  const metrics = await metricsResponse.json();
  const comparison = metrics.comparison;
  document.getElementById("modelMetrics").innerHTML =
    `<table class="metric-table"><thead><tr><th>Model</th><th>Accuracy</th><th>Precision</th><th>Recall</th><th>F1</th></tr></thead><tbody>` +
    Object.entries(comparison).map(([name,m])=>`<tr class="${name===metrics.selected_model?"selected-row":""}"><td>${name}${name===metrics.selected_model?" ✓":""}</td><td>${m.accuracy}</td><td>${m.precision}</td><td>${m.recall}</td><td>${m.f1_score}</td></tr>`).join("") +
    `</tbody></table>`;
}

async function loadRecords() {
  const table = document.getElementById("recordsTable");
  if (!table) return;
  let records = await (await fetch("/api/students")).json();
  const totalStudents = document.getElementById("totalStudents");
  if (totalStudents) totalStudents.textContent = records.length;
  const categoryFilter = document.getElementById("categoryFilter");
  categoryFilter.querySelectorAll("option:not(:first-child)").forEach(option => option.remove());
  [...new Set(records.map(x=>x.category).filter(Boolean))].sort().forEach(category => categoryFilter.add(new Option(category,category)));
  const requestedCategory = new URLSearchParams(window.location.search).get("category");
  if (requestedCategory) {
    const matchingOption = [...categoryFilter.options].find(
      option => option.value.toLowerCase() === requestedCategory.toLowerCase()
    );
    if (matchingOption) categoryFilter.value = matchingOption.value;
  }
  function render() {
    const totalStudents = document.getElementById("totalStudents");
    if (totalStudents) totalStudents.textContent = records.length;
    const search = document.getElementById("recordSearch").value.toLowerCase();
    const filter = categoryFilter.value;
    const [field,direction] = document.getElementById("sortRecords").value.split("-");
    let filtered = records.filter(r => (!filter || r.category===filter) && (!search || r.student_id.toLowerCase().includes(search) || r.student_name.toLowerCase().includes(search)));
    filtered.sort((a,b)=>direction==="asc" ? a[field]-b[field] : b[field]-a[field]);
    table.innerHTML = filtered.map(r => {
      const cls = r.category === "Excellent Performance" ? "excellent" : r.category === "Good Performance" ? "good" : r.category === "Average Performance" ? "average" : r.category === "Needs Improvement" ? "needs" : "risk";
      const weakSubjects = r.weak_subjects || [];
      const weakPreview = weakSubjects.length
        ? weakSubjects.slice(0, 2).map(subject => `<span class="weak-chip">${escapeHtml(subject)}</span>`).join("")
        : `<span class="no-weak-subject">No weak subjects</span>`;
      return `<tr class="student-row" data-id="${r.id}">
        <td><div class="student-cell"><strong>${escapeHtml(r.student_name)}</strong><small>${escapeHtml(r.student_id)}</small></div></td>
        <td>${r.attendance}%</td><td>${r.internal_marks}%</td><td>${r.assignment_marks}%</td><td>${r.previous_marks}%</td>
        <td><span class="category category-${cls}">${escapeHtml(r.category)}</span></td>
        <td><div class="weak-preview">${weakPreview}${weakSubjects.length > 2 ? `<small>+${weakSubjects.length - 2} more</small>` : ""}</div></td>
        <td><button class="details-student" type="button" data-id="${r.id}">View details</button><button class="remove-student" type="button" data-id="${r.id}">Remove</button></td>
      </tr>
      <tr class="student-detail-row" id="detail-${r.id}" hidden>
        <td colspan="8">
          <div class="subject-detail-panel">
            <div class="subject-detail-heading"><strong>Subject-wise improvement details</strong><span>${weakSubjects.length} subject(s) need attention</span></div>
            <div class="subject-detail-grid">${(r.subject_marks || []).map(item => {
              const weak = item.mark < 70;
              return `<div class="subject-detail-item ${weak ? "weak" : "stable"}"><span>${escapeHtml(item.subject)}</span><strong>${item.mark}%</strong><small>${weak ? "Improve" : "Stable"}</small></div>`;
            }).join("")}</div>
          </div>
        </td>
      </tr>`;
    }).join("");
    table.querySelectorAll(".details-student").forEach(button => {
      button.addEventListener("click", () => {
        const detail = document.getElementById(`detail-${button.dataset.id}`);
        if (!detail) return;
        detail.hidden = !detail.hidden;
        button.textContent = detail.hidden ? "View details" : "Hide details";
      });
    });
    table.querySelectorAll(".remove-student").forEach(button => {
      button.addEventListener("click", async () => {
        if (!confirm("Remove this student record?")) return;
        const response = await fetch(`/api/students/${button.dataset.id}`, {method:"DELETE"});
        if (!response.ok) {
          const data = await response.json();
          alert(data.error || "Unable to remove student");
          return;
        }
        records = records.filter(r => r.id !== Number(button.dataset.id));
        render();
      });
    });
  }
  document.getElementById("recordSearch").addEventListener("input",render);
  categoryFilter.addEventListener("change",render);
  document.getElementById("sortRecords").addEventListener("change",render);

  const addForm = document.getElementById("studentAddForm");
  addForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(addForm).entries());
    const response = await fetch("/api/students", {
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify(data)
    });
    const result = await response.json();
    if (!response.ok) {
      alert(result.error || "Unable to add student");
      return;
    }
    addForm.reset();
    records = await (await fetch("/api/students")).json();
    render();
  });
  render();

  const historyResponse = await fetch("/api/prediction-history");
  const history = await historyResponse.json();
  document.getElementById("historyList").innerHTML = history.length ? history.map(item => `<div class="history-item"><div><strong>${escapeHtml(item.student_name || item.student_id)}</strong><small>${escapeHtml(item.created_at)}</small></div><span class="category category-${item.prediction==="At Academic Risk"?"risk":"good"}">${escapeHtml(item.prediction)}</span></div>`).join("") : `<div class="history-item"><small>No prediction history yet. Submit a prediction to begin.</small></div>`;
}

async function loadTeacherPanel() {
  const table = document.getElementById("teacherTable");
  if (!table) return;

  const dialog = document.getElementById("csvDialog");
  document.getElementById("openCsvUpload").addEventListener("click", () => dialog.showModal());
  document.getElementById("closeCsvUpload").addEventListener("click", () => dialog.close());

  let records = [];
  let activeFilter = "all";

  async function refresh() {
    const response = await fetch("/api/students");
    records = await response.json();
    render();
  }

  function render() {
    const search = document.getElementById("teacherSearch").value.trim().toLowerCase();
    const riskCount = records.filter(item => item.category === "At Academic Risk").length;
    const warningCount = records.filter(item =>
      item.early_warning && item.early_warning.level !== "Stable"
    ).length;
    const needsCount = records.filter(item => item.category === "Needs Improvement").length;
    const stableCount = records.filter(item =>
      item.category === "Excellent Performance" || item.category === "Good Performance"
    ).length;
    document.getElementById("teacherTotal").textContent = records.length;
    document.getElementById("teacherRisk").textContent = riskCount;
    document.getElementById("teacherWarning").textContent = warningCount;
    document.getElementById("teacherNeeds").textContent = needsCount;
    document.getElementById("teacherStable").textContent = stableCount;

    const filtered = records.filter(item => {
      const matchesSearch =
        !search ||
        item.student_id.toLowerCase().includes(search) ||
        item.student_name.toLowerCase().includes(search);
      const matchesFilter =
        activeFilter === "all" ||
        (activeFilter === "risk" && item.category === "At Academic Risk") ||
        (activeFilter === "warning" && item.early_warning && item.early_warning.level !== "Stable") ||
        (activeFilter === "needs" && item.category === "Needs Improvement");
      return matchesSearch && matchesFilter;
    });

    table.innerHTML = filtered.length ? filtered.map(item => {
      const overall = Math.round((
        (Number(item.internal_marks) || 0) +
        (Number(item.assignment_marks) || 0) +
        (Number(item.previous_marks) || 0)
      ) / 3);
      const isRisk = item.category === "At Academic Risk";
      const weakSubjects = (item.weak_subjects || []);
      const subjectRows = (item.subject_marks || []).map(subject => {
        const weak = subject.mark < 70;
        return `<div class="monitor-subject ${weak ? "weak" : ""}">
          <span>${escapeHtml(subject.subject)}</span><strong>${subject.mark}%</strong>
        </div>`;
      }).join("");
      const warning = item.early_warning || {level:"Stable", signals:[], actions:[]};
      const warningClass =
        warning.level === "High risk" ? "warning-high" :
        warning.level === "Moderate risk" ? "warning-moderate" :
        warning.level === "Watch" ? "warning-watch" : "warning-stable";
      return `<tr>
        <td><div class="student-cell"><strong>${escapeHtml(item.student_name)}</strong><small>${escapeHtml(item.student_id)}</small></div></td>
        <td><strong>${item.attendance || 0}%</strong></td>
        <td><strong>${overall}%</strong></td>
        <td><span class="warning-badge ${warningClass}">${escapeHtml(warning.level)}</span></td>
        <td><span class="category ${isRisk ? "category-risk" : item.category === "Needs Improvement" ? "category-needs" : "category-good"}">${escapeHtml(item.category || "Pending")}</span></td>
        <td>${weakSubjects.length ? weakSubjects.map(subject => `<span class="weak-chip">${escapeHtml(subject)}</span>`).join("") : `<span class="no-weak-subject">No weak subjects</span>`}</td>
        <td><button type="button" class="teacher-monitor" data-id="${item.id}">${isRisk ? "Review student" : "View subjects"}</button></td>
      </tr>
      <tr class="teacher-subject-row" id="teacher-subject-${item.id}" hidden>
        <td colspan="7">
          <div class="early-warning-detail">
            <div class="early-warning-copy">
              <span>ACADEMIC WARNING</span>
              <strong>${escapeHtml(warning.level)}</strong>
              ${warning.signals.length ? `<small>${warning.signals.map(signal => escapeHtml(signal)).join(" · ")}</small>` : `<small>No current warning signals.</small>`}
            </div>
            <div class="early-warning-actions">
              <strong>Suggested action</strong>
              ${(warning.actions.length ? warning.actions : ["Continue regular academic monitoring."]).map(action => `<span>• ${escapeHtml(action)}</span>`).join("")}
            </div>
          </div>
          <div class="monitor-subject-grid">${subjectRows}</div>
        </td>
      </tr>`;
    }).join("") : `<tr><td colspan="7"><div class="teacher-empty">No matching student records found.</div></td></tr>`;

    table.querySelectorAll(".teacher-monitor").forEach(button => {
      button.addEventListener("click", () => {
        const row = document.getElementById(`teacher-subject-${button.dataset.id}`);
        row.hidden = !row.hidden;
        button.textContent = row.hidden ? (button.textContent.includes("Review") ? "Review student" : "View subjects") : "Hide subjects";
      });
    });
  }

  document.getElementById("teacherSearch").addEventListener("input", render);
  document.querySelectorAll(".risk-tab").forEach(button => {
    button.addEventListener("click", () => {
      document.querySelectorAll(".risk-tab").forEach(tab => tab.classList.remove("active"));
      button.classList.add("active");
      activeFilter = button.dataset.filter;
      render();
    });
  });

  const uploadForm = document.getElementById("csvUploadForm");
  uploadForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = document.getElementById("csvUploadMessage");
    const fileInput = document.getElementById("csvFile");
    if (!fileInput.files.length) {
      message.textContent = "Choose a CSV file first.";
      return;
    }
    message.textContent = "Uploading and importing...";
    const formData = new FormData();
    formData.append("file", fileInput.files[0]);
    try {
      const response = await fetch("/api/students/upload", {method: "POST", body: formData});
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Upload failed");
      message.textContent = `Imported ${result.inserted} new and updated ${result.updated} existing records.`;
      await refresh();
      fileInput.value = "";
    } catch (error) {
      message.textContent = error.message;
    }
  });

  refresh();
}

loadAnalytics();
loadRecords();
loadOverview();
loadTeacherPanel();
