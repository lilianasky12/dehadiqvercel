/* Registration page: role fields, CNIC formatting and location picker. */
(function () {
    "use strict";

    function $(id) { return document.getElementById(id); }

    // ------------------------------------------------------------
    // Show the skill / experience fields only for the Labor role
    // ------------------------------------------------------------
    var roleSelect  = $("role");
    var skillSelect = $("skill");
    var laborFields = document.querySelectorAll("[data-labor-only]");

    function toggleLaborFields() {
        var employer = roleSelect.value === "admin" || roleSelect.value === "employee";

        laborFields.forEach(function (el) {
            el.style.display = employer ? "none" : "";
        });

        skillSelect.required = !employer;
        if (employer) { skillSelect.value = ""; }
    }

    roleSelect.addEventListener("change", toggleLaborFields);
    toggleLaborFields();


    // ------------------------------------------------------------
    // CNIC: type digits, dashes are added automatically
    // ------------------------------------------------------------
    var cnic = $("cnic");

    cnic.addEventListener("input", function () {
        var d = cnic.value.replace(/\D/g, "").slice(0, 13);
        var out = d.slice(0, 5);
        if (d.length > 5)  { out += "-" + d.slice(5, 12); }
        if (d.length > 12) { out += "-" + d.slice(12); }
        cnic.value = out;
    });


    // ------------------------------------------------------------
    // Location: detect with GPS, or click / drag on the map
    // ------------------------------------------------------------
    var statusEl = $("locationStatus");
    var mapDiv   = $("locationMap");
    var latInput = $("latitude");
    var lngInput = $("longitude");
    var areaInput = $("area");

    var hasMap = typeof L !== "undefined";   // false if the Leaflet CDN could not load
    var map = null;
    var marker = null;
    var areaEdited = false;

    var PAKISTAN_CENTER = [30.3753, 69.3451];

    areaInput.addEventListener("input", function () { areaEdited = true; });

    function setPoint(lat, lng, lookupArea) {
        latInput.value = lat.toFixed(6);
        lngInput.value = lng.toFixed(6);
        statusEl.textContent = "✅ Location selected (" + lat.toFixed(5) + ", " + lng.toFixed(5) + ")";
        if (lookupArea) { reverseGeocode(lat, lng); }
    }

    function showMap(lat, lng, zoom) {
        if (!hasMap) { return; }

        mapDiv.style.display = "block";

        if (map === null) {
            map = L.map(mapDiv).setView([lat, lng], zoom);

            L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
                maxZoom: 19,
                attribution: "&copy; OpenStreetMap contributors"
            }).addTo(map);

            map.on("click", function (e) { placeMarker(e.latlng.lat, e.latlng.lng, true); });
        } else {
            map.setView([lat, lng], zoom);
        }

        setTimeout(function () { map.invalidateSize(); }, 200);
    }

    function placeMarker(lat, lng, lookupArea) {
        if (hasMap && map !== null) {
            if (marker === null) {
                marker = L.marker([lat, lng], { draggable: true }).addTo(map);
                marker.on("dragend", function () {
                    var p = marker.getLatLng();
                    setPoint(p.lat, p.lng, true);
                });
            } else {
                marker.setLatLng([lat, lng]);
            }
        }
        setPoint(lat, lng, lookupArea);
    }

    // Turns coordinates into a readable area name (free OpenStreetMap service).
    function reverseGeocode(lat, lng) {
        var url = "https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=16" +
                  "&lat=" + encodeURIComponent(lat) + "&lon=" + encodeURIComponent(lng);

        fetch(url, { headers: { "Accept": "application/json" } })
            .then(function (res) { return res.json(); })
            .then(function (data) {
                var a = data.address || {};
                var parts = [
                    a.suburb || a.neighbourhood || a.village || a.hamlet,
                    a.city || a.town || a.county || a.state_district
                ].filter(Boolean);

                var text = parts.join(", ");
                if (text && !areaEdited) { areaInput.value = text; }
            })
            .catch(function () { /* offline: the user can type the area */ });
    }

    function detectLocation() {
        if (!navigator.geolocation) {
            statusEl.textContent = "❌ Location is not supported by this browser." +
                (hasMap ? " Click on the map to choose your location." : "");
            showMap(PAKISTAN_CENTER[0], PAKISTAN_CENTER[1], 5);
            return;
        }

        statusEl.textContent = "📍 Detecting your location...";

        navigator.geolocation.getCurrentPosition(
            function (position) {
                var lat = position.coords.latitude;
                var lng = position.coords.longitude;
                showMap(lat, lng, 15);
                placeMarker(lat, lng, true);
            },
            function (error) {
                var messages = {
                    1: "❌ Location permission denied.",
                    2: "❌ Location could not be detected.",
                    3: "❌ Location request timed out."
                };
                statusEl.textContent = (messages[error.code] || "❌ Unable to detect location.") +
                    (hasMap ? " Click on the map to choose your location instead." : "");
                showMap(PAKISTAN_CENTER[0], PAKISTAN_CENTER[1], 5);
            },
            { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
        );
    }

    $("locationBtn").addEventListener("click", detectLocation);

    // If the form came back with errors, restore the chosen location.
    var savedLat = parseFloat(latInput.value);
    var savedLng = parseFloat(lngInput.value);
    if (!isNaN(savedLat) && !isNaN(savedLng)) {
        areaEdited = areaInput.value !== "";
        showMap(savedLat, savedLng, 15);
        placeMarker(savedLat, savedLng, false);
    }
})();
