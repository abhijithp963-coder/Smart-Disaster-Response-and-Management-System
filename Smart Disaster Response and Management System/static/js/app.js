document.addEventListener("DOMContentLoaded", () => {
  const latInput = document.getElementById("latInput");
  const lngInput = document.getElementById("lngInput");

  let defaultLat = 9.5916;
  let defaultLng = 76.5222;

  if (navigator.geolocation) {
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        defaultLat = pos.coords.latitude;
        defaultLng = pos.coords.longitude;
        if (latInput && lngInput) {
          latInput.value = defaultLat.toFixed(4);
          lngInput.value = defaultLng.toFixed(4);
        }
        loadWeather(defaultLat, defaultLng);
      },
      () => loadWeather(defaultLat, defaultLng)
    );
  } else {
    loadWeather(defaultLat, defaultLng);
  }

  const mapEl = document.getElementById("map");
  if (mapEl && typeof L !== "undefined") {
    const map = L.map("map").setView([defaultLat, defaultLng], 10);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);

    fetch("/api/map-data")
      .then((r) => r.json())
      .then((data) => {
        data.emergencies.forEach((e) => {
          const color = e.ai_priority === "High" ? "red" : e.ai_priority === "Medium" ? "orange" : "blue";
          L.circleMarker([e.lat, e.lng], { radius: 9, color, fillOpacity: 0.75 })
            .addTo(map)
            .bindPopup(`<b>${e.disaster_type}</b><br>Priority: ${e.ai_priority}<br>Trapped: ${e.people_trapped}`);
        });
        data.shelters.forEach((s) => {
          L.marker([s.lat, s.lng])
            .addTo(map)
            .bindPopup(`<b>Shelter: ${s.name}</b><br>${s.occupancy}/${s.capacity} occupied`);
        });
      });
  }

  const form = document.getElementById("emergencyForm");
  if (form) {
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(form);
      fd.set("injuries_reported", document.getElementById("injuriesCheck").checked ? "true" : "false");
      const res = await fetch("/api/emergencies", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) {
        alert(data.error || "Please log in first to submit an emergency.");
        return;
      }
      alert(`Emergency logged (#${data.id}) with AI Priority: ${data.ai_priority}`);
      window.location.reload();
    });
  }

  const sosBtn = document.getElementById("sosBtn");
  if (sosBtn) {
    sosBtn.addEventListener("click", async () => {
      const lat = latInput ? parseFloat(latInput.value) : defaultLat;
      const lng = lngInput ? parseFloat(lngInput.value) : defaultLng;
      const res = await fetch("/api/sos", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ latitude: lat, longitude: lng }),
      });
      if (res.ok) {
        alert("ONE-TAP SOS dispatched with High priority!");
        window.location.reload();
      } else {
        alert("Unable to send SOS. Check login status.");
      }
    });
  }
});

function loadWeather(lat, lon) {
  const box = document.getElementById("weatherBox");
  if (!box) return;
  fetch(`/api/weather?lat=${lat}&lon=${lon}`)
    .then((r) => r.json())
    .then((w) => {
      box.innerHTML = `<strong>${w.city}</strong>: ${w.temp_c}°C, ${w.condition} (Humidity: ${w.humidity}%)`;
    });
}