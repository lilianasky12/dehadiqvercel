/* Admin / Employee dashboard: find nearby workers. */
(function () {
    "use strict";

    var app = document.getElementById("employerApp");
    var API_URL = app.dataset.apiUrl;

    var statusEl  = document.getElementById("locationStatus");
    var mapEl     = document.getElementById("nearbyMap");
    var resultsEl = document.getElementById("nearbyWorkers");
    var skillEl   = document.getElementById("workerSkill");

    var hasMap = typeof L !== "undefined";   // false if the Leaflet CDN could not load

    var userLatitude  = null;
    var userLongitude = null;
    var nearbyMap     = null;
    var userMarker    = null;
    var laborMarkers  = [];


    // Escapes text before it is put into HTML.
    function esc(value) {
        var div = document.createElement("div");
        div.textContent = (value === null || value === undefined) ? "" : String(value);
        return div.innerHTML;
    }

    function showMessage(icon, title, text) {
        resultsEl.innerHTML =
            '<div class="empty-state">' +
            '<div class="empty-icon">' + icon + '</div>' +
            '<h3>' + esc(title) + '</h3>' +
            '<p>' + esc(text) + '</p>' +
            '</div>';
    }


    // ------------------------------------------------------------
    // Get the employer's location
    // ------------------------------------------------------------
    function getMyLocation() {
        if (!navigator.geolocation) {
            statusEl.textContent = "❌ Location is not supported by this browser.";
            return;
        }

        statusEl.textContent = "📍 Getting your location...";

        navigator.geolocation.getCurrentPosition(
            function (position) {
                userLatitude  = position.coords.latitude;
                userLongitude = position.coords.longitude;

                statusEl.textContent = "✅ Location detected successfully";

                if (!hasMap) { return; }

                mapEl.style.display = "block";

                if (nearbyMap === null) {
                    nearbyMap = L.map("nearbyMap").setView([userLatitude, userLongitude], 14);

                    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
                        maxZoom: 19,
                        attribution: "&copy; OpenStreetMap contributors"
                    }).addTo(nearbyMap);
                } else {
                    nearbyMap.setView([userLatitude, userLongitude], 14);
                }

                if (userMarker !== null) { nearbyMap.removeLayer(userMarker); }

                userMarker = L.marker([userLatitude, userLongitude]).addTo(nearbyMap);
                userMarker.bindPopup("<b>📍 Your Location</b>");

                setTimeout(function () { nearbyMap.invalidateSize(); }, 200);
            },
            function (error) {
                var messages = {
                    1: "❌ Location permission denied.",
                    2: "❌ Location could not be detected.",
                    3: "❌ Location request timed out."
                };
                statusEl.textContent = messages[error.code] || "❌ Unable to detect location.";
            },
            { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
        );
    }


    // ------------------------------------------------------------
    // Ask the server for nearby workers
    // ------------------------------------------------------------
    function findNearbyWorkers() {
        if (userLatitude === null || userLongitude === null) {
            alert("Please click 'Use My Location' first.");
            return;
        }

        showMessage("🔎", "Finding nearby workers...", "Please wait.");

        var formData = new FormData();
        formData.append("latitude", userLatitude);
        formData.append("longitude", userLongitude);
        formData.append("skill", skillEl.value);

        fetch(API_URL, { method: "POST", body: formData, credentials: "same-origin" })
            .then(function (res) { return res.json(); })
            .then(function (data) {
                if (!data.success) {
                    showMessage("❌", "Error", data.message || "Something went wrong.");
                    return;
                }
                showWorkers(data.workers);
                showLaborMarkers(data.workers);
            })
            .catch(function () {
                showMessage("❌", "Connection Error", "Could not connect to the server.");
            });
    }


    // ------------------------------------------------------------
    // Map markers for workers
    // ------------------------------------------------------------
    function showLaborMarkers(workers) {
        if (!hasMap || nearbyMap === null) { return; }

        laborMarkers.forEach(function (m) { nearbyMap.removeLayer(m); });
        laborMarkers = [];

        workers.forEach(function (worker) {
            var lat = parseFloat(worker.latitude);
            var lng = parseFloat(worker.longitude);
            if (isNaN(lat) || isNaN(lng)) { return; }

            var marker = L.marker([lat, lng]).addTo(nearbyMap);

            marker.bindPopup(
                "<div>" +
                "<strong>👷 " + esc(worker.name) + "</strong><br><br>" +
                "<strong>Skill:</strong> " + esc(worker.skill) + "<br>" +
                "<strong>Experience:</strong> " + esc(worker.experience_years) + " years<br>" +
                "<strong>Area:</strong> " + esc(worker.area) + "<br>" +
                "<strong>Distance:</strong> " + esc(worker.distance) + " KM" +
                "</div>"
            );

            laborMarkers.push(marker);
        });

        // Zoom so you and the workers are all visible.
        if (laborMarkers.length > 0 && userMarker !== null) {
            var group = L.featureGroup([userMarker].concat(laborMarkers));
            nearbyMap.fitBounds(group.getBounds().pad(0.2), { maxZoom: 15 });
        }
    }


    // ------------------------------------------------------------
    // Worker cards
    // ------------------------------------------------------------
    function showWorkers(workers) {
        if (!workers || workers.length === 0) {
            showMessage("👷", "No nearby workers found", "Try another skill or location.");
            return;
        }

        resultsEl.innerHTML =
            '<div style="margin-bottom:15px;">' +
            '<span class="small-label">AVAILABLE WORKERS</span>' +
            '<h3 style="margin-top:5px;">' + workers.length + ' Worker(s) Found</h3>' +
            '</div>';

        workers.forEach(function (worker) {
            var card = document.createElement("div");
            card.className = "worker-card";

            card.innerHTML =
                '<div class="worker-header">' +
                    '<h3 style="margin:0;">👷 ' + esc(worker.name) + '</h3>' +
                    '<span class="worker-distance">📍 ' + esc(worker.distance) + ' KM</span>' +
                '</div>' +
                '<div class="worker-info">' +
                    '<strong>Skill:</strong> ' + esc(worker.skill || "Not specified") + '<br>' +
                    '<strong>Experience:</strong> ' + esc(worker.experience_years || 0) + ' years<br>' +
                    '<strong>Area:</strong> ' + esc(worker.area || "Not specified") +
                '</div>' +
                '<button type="button" class="btn primary-btn full-btn contact-btn" ' +
                        'style="margin-top:12px;">📞 Contact Worker</button>';

            card.querySelector(".contact-btn").addEventListener("click", function () {
                contactWorker(worker.name);
            });

            resultsEl.appendChild(card);
        });
    }

    function contactWorker(name) {
        alert("Contact feature for " + name + " will be added next.");
    }


    document.getElementById("locationBtn").addEventListener("click", getMyLocation);
    document.getElementById("findBtn").addEventListener("click", findNearbyWorkers);
})();
