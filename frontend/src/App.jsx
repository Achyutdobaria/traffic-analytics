import { useEffect, useState } from "react";
import axios from "axios";
import {
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  ResponsiveContainer,
  Legend,
} from "recharts";

const API_BASE =
  import.meta.env.VITE_API_URL || `http://${window.location.hostname}:8000`;

const CLASS_LABELS = {
  car: "Cars",
  bus: "Buses",
  truck: "Trucks",
  bike: "Bikes",
};

const PIE_COLORS = ["#2563eb", "#16a34a", "#f59e0b", "#8b5cf6"];

const LEVEL_STYLES = {
  LOW: { background: "#dcfce7", color: "#166534" },
  MODERATE: { background: "#fef9c3", color: "#854d0e" },
  HIGH: { background: "#ffedd5", color: "#9a3412" },
  SEVERE: { background: "#fee2e2", color: "#991b1b" },
};

export default function App() {
  const [activeTab, setActiveTab] = useState("overview");
  const [cameras, setCameras] = useState([]);
  const [selectedCamera, setSelectedCamera] = useState("");
  const [uploadCamera, setUploadCamera] = useState("1");
  const [uploadFile, setUploadFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [uploadStatus, setUploadStatus] = useState("");

  const [settingsList, setSettingsList] = useState([]);
  const [settingsForm, setSettingsForm] = useState({});
  const [settingsSaved, setSettingsSaved] = useState("");

  const [newCamName, setNewCamName] = useState("");
  const [newCamLoc, setNewCamLoc] = useState("");

  const [summary, setSummary] = useState({
    counts_by_class: [],
    recent_congestion_events: [],
    sessions: [],
    camera_comparison: [],
  });
  const [loading, setLoading] = useState(true);

  const loadDashboardPayload = async (camId) => {
    const [camRes, sumRes, setRes] = await Promise.all([
      axios.get(`${API_BASE}/api/cameras`),
      axios.get(`${API_BASE}/api/dashboard/summary`, {
        params: camId ? { camera_id: camId } : {},
      }),
      axios.get(`${API_BASE}/api/settings`),
    ]);
    const map = {};
    setRes.data.forEach((s) => {
      map[s.setting_key] = s.setting_value;
    });
    return {
      cameras: camRes.data,
      summary: sumRes.data,
      settingsList: setRes.data,
      settingsMap: map,
    };
  };

  const fetchData = async (camId = selectedCamera) => {
    setLoading(true);
    try {
      const data = await loadDashboardPayload(camId);
      setCameras(data.cameras);
      setSummary(data.summary);
      setSettingsList(data.settingsList);
      setSettingsForm(data.settingsMap);
    } catch (err) {
      console.error("Failed to fetch dashboard data:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    loadDashboardPayload(selectedCamera)
      .then((data) => {
        if (!active) return;
        setCameras(data.cameras);
        setSummary(data.summary);
        setSettingsList(data.settingsList);
        setSettingsForm(data.settingsMap);
      })
      .catch((err) => {
        console.error("Failed to fetch dashboard data:", err);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedCamera]);

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!uploadFile) return;

    setUploading(true);
    setUploadStatus("Uploading video to Jetson Orin Nano and running YOLOv8 + ByteTrack...");
    try {
      const formData = new FormData();
      formData.append("file", uploadFile);
      formData.append("camera_id", uploadCamera);

      const res = await axios.post(`${API_BASE}/api/videos/upload`, formData, {
        headers: { "Content-Type": "multipart/form-data" },
        timeout: 300000,
      });

      setUploadStatus(`Completed: ${res.data.output.join(" | ")}`);
      setUploadFile(null);
      await fetchData(selectedCamera);
    } catch (err) {
      const msg = err.response?.data?.detail || err.message;
      setUploadStatus(`Error: ${msg}`);
    } finally {
      setUploading(false);
    }
  };

  const handleSaveSettings = async (e) => {
    e.preventDefault();
    await axios.put(`${API_BASE}/api/settings`, { settings: settingsForm });
    setSettingsSaved("Thresholds and inference parameters saved to PostgreSQL!");
    setTimeout(() => setSettingsSaved(""), 3500);
    fetchData(selectedCamera);
  };

  const handleAddCamera = async (e) => {
    e.preventDefault();
    if (!newCamName || !newCamLoc) return;
    await axios.post(`${API_BASE}/api/cameras`, {
      camera_name: newCamName,
      location_name: newCamLoc,
    });
    setNewCamName("");
    setNewCamLoc("");
    fetchData(selectedCamera);
  };

  const handleExportCSV = () => {
    const headers = ["EventID", "Camera", "Location", "VehiclesPerMin", "CongestionLevel", "RuleApplied"];
    const rows = summary.recent_congestion_events.map((ev) => [
      ev.event_id,
      ev.camera_name,
      `"${ev.location_name}"`,
      ev.total_vehicles,
      ev.congestion_level,
      `"${ev.threshold_rule_applied}"`,
    ]);
    const csv = [headers.join(","), ...rows.map((r) => r.join(","))].join("\n");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "traffic_analytics_report.csv";
    a.click();
  };

  const handleReset = async () => {
    if (!window.confirm("Clear all recorded sessions and counts from PostgreSQL?")) return;
    await axios.delete(`${API_BASE}/api/sessions/reset`);
    setUploadStatus("");
    fetchData(selectedCamera);
  };

  const totalVehicles = summary.counts_by_class.reduce(
    (acc, item) => acc + Number(item.total),
    0
  );

  const avgConfidence =
    summary.sessions.length > 0
      ? (
          (summary.sessions.reduce((acc, s) => acc + Number(s.avg_confidence || 0), 0) /
            summary.sessions.length) *
          100
        ).toFixed(1)
      : "0.0";

  const pieData = summary.counts_by_class.map((item) => ({
    name: CLASS_LABELS[item.vehicle_class] || item.vehicle_class,
    value: Number(item.total),
  }));

  const sessionTrendData = [...summary.sessions].reverse().map((s) => ({
    name: `#${s.session_id} (${s.camera_name})`,
    crossings: Number(s.detected_crossings),
    confidence: Number((Number(s.avg_confidence) * 100).toFixed(1)),
  }));

  return (
    <div style={{ fontFamily: "system-ui, -apple-system, sans-serif", background: "#f3f4f6", minHeight: "100vh", padding: "24px", color: "#111827" }}>
      <div style={{ maxWidth: "1220px", margin: "0 auto" }}>
        {/* Top Header */}
        <header style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: "12px", marginBottom: "20px", background: "#fff", padding: "18px 22px", borderRadius: "10px", boxShadow: "0 1px 3px rgba(0,0,0,0.06)" }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
              <h1 style={{ margin: 0, fontSize: "22px" }}>AI Traffic Monitoring & Analytics DBMS</h1>
              <span style={{ background: "#dcfce7", color: "#166534", fontSize: "12px", fontWeight: 700, padding: "2px 8px", borderRadius: "999px" }}>
                ● JETSON ONLINE
              </span>
            </div>
            <p style={{ margin: "4px 0 0", color: "#4b5563", fontSize: "13px" }}>
              Group 2 • NVIDIA Jetson Orin Nano • YOLOv8 + ByteTrack + PostgreSQL
            </p>
          </div>

          <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", alignItems: "center" }}>
            <select
              value={selectedCamera}
              onChange={(e) => setSelectedCamera(e.target.value)}
              style={{ padding: "8px 12px", borderRadius: "6px", border: "1px solid #d1d5db", background: "#fff", fontSize: "13px" }}
            >
              <option value="">All Cameras (Combined)</option>
              {cameras.map((c) => (
                <option key={c.camera_id} value={c.camera_id}>
                  {c.camera_name} — {c.location_name}
                </option>
              ))}
            </select>
            <button
              onClick={() => fetchData(selectedCamera)}
              disabled={loading}
              style={{ padding: "8px 14px", background: "#2563eb", color: "#fff", border: "none", borderRadius: "6px", cursor: loading ? "wait" : "pointer", fontWeight: 600, fontSize: "13px", opacity: loading ? 0.75 : 1 }}
            >
              {loading ? "Refreshing..." : "Refresh"}
            </button>
            <button
              onClick={handleExportCSV}
              style={{ padding: "8px 14px", background: "#0f172a", color: "#fff", border: "none", borderRadius: "6px", cursor: "pointer", fontWeight: 600, fontSize: "13px" }}
            >
              Export CSV
            </button>
            <button
              onClick={handleReset}
              style={{ padding: "8px 12px", background: "#fee2e2", color: "#991b1b", border: "1px solid #fecaca", borderRadius: "6px", cursor: "pointer", fontWeight: 600, fontSize: "13px" }}
            >
              Reset DB
            </button>
          </div>
        </header>

        {/* Navigation Tabs */}
        <nav style={{ display: "flex", gap: "8px", marginBottom: "20px" }}>
          {[
            { id: "overview", label: "Overview & Analytics" },
            { id: "sessions", label: "Sessions & Congestion Logs" },
            { id: "cameras", label: "Camera Nodes" },
            { id: "settings", label: "System Settings & Rules" },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              style={{
                padding: "10px 18px",
                borderRadius: "8px",
                border: "none",
                cursor: "pointer",
                fontWeight: 600,
                fontSize: "14px",
                background: activeTab === tab.id ? "#2563eb" : "#fff",
                color: activeTab === tab.id ? "#fff" : "#374151",
                boxShadow: "0 1px 2px rgba(0,0,0,0.05)",
              }}
            >
              {tab.label}
            </button>
          ))}
        </nav>

        {/* Upload Bar */}
        <form
          onSubmit={handleUpload}
          style={{
            padding: "14px 20px",
            border: "1px solid #bfdbfe",
            borderRadius: "10px",
            background: "#eff6ff",
            marginBottom: "20px",
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "12px",
          }}
        >
          <div>
            <strong style={{ fontSize: "14px", display: "block", color: "#1e3a8a" }}>
              Edge AI Video Ingestion (.mp4)
            </strong>
            <span style={{ fontSize: "12px", color: "#1d4ed8" }}>
              Upload a traffic clip to run YOLOv8 + ByteTrack on Jetson Orin Nano and persist to PostgreSQL
            </span>
          </div>

          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "10px" }}>
            <select
              value={uploadCamera}
              onChange={(e) => setUploadCamera(e.target.value)}
              disabled={uploading}
              style={{ padding: "8px 10px", borderRadius: "6px", border: "1px solid #93c5fd", background: "#fff", fontSize: "13px" }}
            >
              {cameras.map((c) => (
                <option key={c.camera_id} value={c.camera_id}>
                  {c.camera_name} ({c.location_name})
                </option>
              ))}
            </select>

            <input
              type="file"
              accept=".mp4,video/mp4"
              disabled={uploading}
              onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
              style={{ fontSize: "13px" }}
            />

            <button
              type="submit"
              disabled={!uploadFile || uploading}
              style={{
                padding: "8px 16px",
                background: !uploadFile || uploading ? "#93c5fd" : "#16a34a",
                color: "#fff",
                border: "none",
                borderRadius: "6px",
                cursor: !uploadFile || uploading ? "not-allowed" : "pointer",
                fontWeight: 600,
                fontSize: "13px",
              }}
            >
              {uploading ? "Running Edge AI..." : "Upload & Analyze"}
            </button>
          </div>

          {uploadStatus && (
            <div style={{ width: "100%", fontSize: "13px", fontWeight: 500, color: uploadStatus.startsWith("Error") ? "#b91c1c" : "#15803d" }}>
              {uploadStatus}
            </div>
          )}
        </form>

        {/* TAB 1: OVERVIEW & CHARTS */}
        {activeTab === "overview" && (
          <>
            {/* KPI Cards */}
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: "14px", marginBottom: "20px" }}>
              <div style={{ padding: "16px", borderRadius: "10px", background: "#1e3a8a", color: "#fff" }}>
                <div style={{ fontSize: "12px", opacity: 0.85, fontWeight: 600 }}>TOTAL VEHICLES</div>
                <div style={{ fontSize: "28px", fontWeight: "bold", marginTop: "4px" }}>{totalVehicles}</div>
              </div>
              {["car", "bus", "truck", "bike"].map((cls) => {
                const found = summary.counts_by_class.find((i) => i.vehicle_class === cls);
                return (
                  <div key={cls} style={{ padding: "16px", borderRadius: "10px", background: "#fff", boxShadow: "0 1px 2px rgba(0,0,0,0.05)" }}>
                    <div style={{ fontSize: "12px", color: "#6b7280", fontWeight: 600 }}>{CLASS_LABELS[cls].toUpperCase()}</div>
                    <div style={{ fontSize: "28px", fontWeight: "bold", marginTop: "4px" }}>{found ? found.total : 0}</div>
                  </div>
                );
              })}
              <div style={{ padding: "16px", borderRadius: "10px", background: "#fff", boxShadow: "0 1px 2px rgba(0,0,0,0.05)" }}>
                <div style={{ fontSize: "12px", color: "#6b7280", fontWeight: 600 }}>AVG AI CONFIDENCE</div>
                <div style={{ fontSize: "28px", fontWeight: "bold", marginTop: "4px", color: "#16a34a" }}>{avgConfidence}%</div>
              </div>
            </div>

            {/* Charts Grid */}
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(360px, 1fr))", gap: "20px", marginBottom: "20px" }}>
              {/* Bar Chart */}
              <div style={{ padding: "20px", borderRadius: "10px", background: "#fff", boxShadow: "0 1px 3px rgba(0,0,0,0.05)" }}>
                <h2 style={{ marginTop: 0, fontSize: "16px" }}>Vehicle Counts by Category</h2>
                <div style={{ width: "100%", height: 260 }}>
                  <ResponsiveContainer>
                    <BarChart data={summary.counts_by_class}>
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis dataKey="vehicle_class" tickFormatter={(v) => CLASS_LABELS[v] || v} />
                      <YAxis allowDecimals={false} />
                      <Tooltip />
                      <Bar dataKey="total" fill="#2563eb" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              {/* Pie Chart */}
              <div style={{ padding: "20px", borderRadius: "10px", background: "#fff", boxShadow: "0 1px 3px rgba(0,0,0,0.05)" }}>
                <h2 style={{ marginTop: 0, fontSize: "16px" }}>Fleet Composition Share</h2>
                <div style={{ width: "100%", height: 260 }}>
                  <ResponsiveContainer>
                    <PieChart>
                      <Pie data={pieData} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={85} label>
                        {pieData.map((_, idx) => (
                          <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip />
                      <Legend />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              </div>

              {/* Camera Comparison Chart */}
              <div style={{ padding: "20px", borderRadius: "10px", background: "#fff", boxShadow: "0 1px 3px rgba(0,0,0,0.05)" }}>
                <h2 style={{ marginTop: 0, fontSize: "16px" }}>Multi-Location Traffic Comparison (SQL View)</h2>
                <div style={{ width: "100%", height: 260 }}>
                  <ResponsiveContainer>
                    <BarChart data={summary.camera_comparison}>
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis dataKey="camera_name" />
                      <YAxis allowDecimals={false} />
                      <Tooltip />
                      <Bar dataKey="total_vehicles_counted" name="Total Vehicles" fill="#16a34a" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              {/* Session Trend Area Chart */}
              <div style={{ padding: "20px", borderRadius: "10px", background: "#fff", boxShadow: "0 1px 3px rgba(0,0,0,0.05)" }}>
                <h2 style={{ marginTop: 0, fontSize: "16px" }}>Session Crossing Volume Trend</h2>
                <div style={{ width: "100%", height: 260 }}>
                  <ResponsiveContainer>
                    <AreaChart data={sessionTrendData}>
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis dataKey="name" />
                      <YAxis allowDecimals={false} />
                      <Tooltip />
                      <Area type="monotone" dataKey="crossings" name="Vehicle Crossings" stroke="#7c3aed" fill="#ddd6fe" />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          </>
        )}

        {/* TAB 2: SESSIONS & CONGESTION LOGS */}
        {activeTab === "sessions" && (
          <>
            <div style={{ padding: "20px", borderRadius: "10px", background: "#fff", marginBottom: "20px", boxShadow: "0 1px 3px rgba(0,0,0,0.05)" }}>
              <h2 style={{ marginTop: 0, fontSize: "17px" }}>Congestion Events Log</h2>
              <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left", fontSize: "14px" }}>
                <thead>
                  <tr style={{ borderBottom: "2px solid #e5e7eb", color: "#4b5563" }}>
                    <th style={{ padding: "10px 8px" }}>Camera</th>
                    <th style={{ padding: "10px 8px" }}>Location</th>
                    <th style={{ padding: "10px 8px" }}>Vehicles / Min</th>
                    <th style={{ padding: "10px 8px" }}>Congestion Level</th>
                    <th style={{ padding: "10px 8px" }}>Threshold Rule</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.recent_congestion_events.map((ev) => {
                    const badge = LEVEL_STYLES[ev.congestion_level] || {};
                    return (
                      <tr key={ev.event_id} style={{ borderBottom: "1px solid #e5e7eb" }}>
                        <td style={{ padding: "10px 8px", fontWeight: 600 }}>{ev.camera_name}</td>
                        <td style={{ padding: "10px 8px" }}>{ev.location_name}</td>
                        <td style={{ padding: "10px 8px" }}>{ev.total_vehicles}</td>
                        <td style={{ padding: "10px 8px" }}>
                          <span style={{ padding: "3px 10px", borderRadius: "999px", fontSize: "12px", fontWeight: "bold", ...badge }}>
                            {ev.congestion_level}
                          </span>
                        </td>
                        <td style={{ padding: "10px 8px", color: "#4b5563", fontFamily: "monospace", fontSize: "13px" }}>{ev.threshold_rule_applied}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div style={{ padding: "20px", borderRadius: "10px", background: "#fff", boxShadow: "0 1px 3px rgba(0,0,0,0.05)" }}>
              <h2 style={{ marginTop: 0, fontSize: "17px" }}>Analysis Sessions & AI Model Performance (v_session_analytics)</h2>
              <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left", fontSize: "14px" }}>
                <thead>
                  <tr style={{ borderBottom: "2px solid #e5e7eb", color: "#4b5563" }}>
                    <th style={{ padding: "10px 8px" }}>Session</th>
                    <th style={{ padding: "10px 8px" }}>Camera</th>
                    <th style={{ padding: "10px 8px" }}>Video File</th>
                    <th style={{ padding: "10px 8px" }}>Resolution / FPS</th>
                    <th style={{ padding: "10px 8px" }}>Model / Tracker</th>
                    <th style={{ padding: "10px 8px" }}>Crossings</th>
                    <th style={{ padding: "10px 8px" }}>Avg Confidence</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.sessions.map((s) => (
                    <tr key={s.session_id} style={{ borderBottom: "1px solid #e5e7eb" }}>
                      <td style={{ padding: "10px 8px" }}>#{s.session_id}</td>
                      <td style={{ padding: "10px 8px" }}>{s.camera_name}</td>
                      <td style={{ padding: "10px 8px", fontFamily: "monospace" }}>{s.file_name}</td>
                      <td style={{ padding: "10px 8px" }}>{s.resolution} @ {s.fps} FPS</td>
                      <td style={{ padding: "10px 8px" }}>{s.model_version} + {s.tracker_algorithm}</td>
                      <td style={{ padding: "10px 8px", fontWeight: "bold" }}>{s.detected_crossings}</td>
                      <td style={{ padding: "10px 8px" }}>{(Number(s.avg_confidence) * 100).toFixed(1)}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}

        {/* TAB 3: CAMERA NODES */}
        {activeTab === "cameras" && (
          <div style={{ padding: "20px", borderRadius: "10px", background: "#fff", boxShadow: "0 1px 3px rgba(0,0,0,0.05)" }}>
            <h2 style={{ marginTop: 0, fontSize: "17px" }}>Registered Camera Locations</h2>
            <form onSubmit={handleAddCamera} style={{ display: "flex", flexWrap: "wrap", gap: "10px", marginBottom: "20px" }}>
              <input
                type="text"
                placeholder="Camera ID (e.g., CAM-05)"
                value={newCamName}
                onChange={(e) => setNewCamName(e.target.value)}
                style={{ padding: "8px 12px", borderRadius: "6px", border: "1px solid #d1d5db" }}
              />
              <input
                type="text"
                placeholder="Intersection / Highway Location"
                value={newCamLoc}
                onChange={(e) => setNewCamLoc(e.target.value)}
                style={{ padding: "8px 12px", borderRadius: "6px", border: "1px solid #d1d5db", minWidth: "280px" }}
              />
              <button
                type="submit"
                style={{ padding: "8px 16px", background: "#2563eb", color: "#fff", border: "none", borderRadius: "6px", fontWeight: 600, cursor: "pointer" }}
              >
                + Add Camera Node
              </button>
            </form>

            <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left", fontSize: "14px" }}>
              <thead>
                <tr style={{ borderBottom: "2px solid #e5e7eb", color: "#4b5563" }}>
                  <th style={{ padding: "10px 8px" }}>ID</th>
                  <th style={{ padding: "10px 8px" }}>Camera Name</th>
                  <th style={{ padding: "10px 8px" }}>Location</th>
                  <th style={{ padding: "10px 8px" }}>Sessions Processed</th>
                  <th style={{ padding: "10px 8px" }}>Total Vehicles Counted</th>
                </tr>
              </thead>
              <tbody>
                {cameras.map((c) => (
                  <tr key={c.camera_id} style={{ borderBottom: "1px solid #e5e7eb" }}>
                    <td style={{ padding: "10px 8px" }}>{c.camera_id}</td>
                    <td style={{ padding: "10px 8px", fontWeight: 600 }}>{c.camera_name}</td>
                    <td style={{ padding: "10px 8px" }}>{c.location_name}</td>
                    <td style={{ padding: "10px 8px" }}>{c.total_sessions}</td>
                    <td style={{ padding: "10px 8px", fontWeight: "bold" }}>{c.total_vehicles_counted}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* TAB 4: SYSTEM SETTINGS & CONGESTION RULES */}
        {activeTab === "settings" && (
          <div style={{ padding: "20px", borderRadius: "10px", background: "#fff", boxShadow: "0 1px 3px rgba(0,0,0,0.05)", maxWidth: "720px" }}>
            <h2 style={{ marginTop: 0, fontSize: "17px" }}>Configurable Analytics & Congestion Rules (PostgreSQL)</h2>
            <p style={{ color: "#4b5563", fontSize: "13px", marginBottom: "18px" }}>
              Adjust congestion classification thresholds (vehicles/min) and edge-AI parameters stored in <code>system_settings</code>. New ingestion sessions automatically apply these rules.
            </p>
            <form onSubmit={handleSaveSettings}>
              {settingsList.map((s) => (
                <div key={s.setting_key} style={{ marginBottom: "14px" }}>
                  <label style={{ display: "block", fontWeight: 600, fontSize: "14px", marginBottom: "4px" }}>
                    {s.setting_key}
                  </label>
                  <div style={{ fontSize: "12px", color: "#6b7280", marginBottom: "6px" }}>{s.description}</div>
                  <input
                    type="text"
                    value={settingsForm[s.setting_key] || ""}
                    onChange={(e) => setSettingsForm({ ...settingsForm, [s.setting_key]: e.target.value })}
                    style={{ padding: "8px 12px", borderRadius: "6px", border: "1px solid #d1d5db", width: "220px" }}
                  />
                </div>
              ))}
              <button
                type="submit"
                style={{ padding: "10px 18px", background: "#16a34a", color: "#fff", border: "none", borderRadius: "6px", fontWeight: 600, cursor: "pointer" }}
              >
                Save Settings to Database
              </button>
              {settingsSaved && (
                <span style={{ marginLeft: "12px", color: "#15803d", fontWeight: 600, fontSize: "13px" }}>
                  {settingsSaved}
                </span>
              )}
            </form>
          </div>
        )}
      </div>
    </div>
  );
}
