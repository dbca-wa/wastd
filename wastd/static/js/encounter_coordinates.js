(function () {
    "use strict";

    const FIELD_ID = "id_where";

    function initialiseCoordinates(field) {
        if (!field || field.options.fieldid !== FIELD_ID) {
            return;
        }

        const map = field._map;
        // Preserve high-precision GPS coordinates when Leaflet serializes geometry.
        field.store.options.precision = 15;
        const mapContainer = map.getContainer();

        if (document.getElementById("encounter-exact-coordinates")) {
            return;
        }

        // Create coordinate inputs below the existing Leaflet map.
        const container = document.createElement("div");
        container.id = "encounter-exact-coordinates";
        container.className = "mt-3 mb-3";

        container.innerHTML = `
            <div class="card">
                <div class="card-body">
                    <h5>Exact GPS Coordinates</h5>

                    <p class="text-muted">
                        Enter coordinates in decimal degrees
                        (WGS84 / EPSG:4326).
                    </p>

                    <div class="row">
                        <div class="col-md-6">
                            <label for="encounter-latitude">
                                Latitude
                            </label>
                            <input
                                type="number"
                                id="encounter-latitude"
                                class="form-control"
                                step="any"
                                min="-90"
                                max="90"
                                placeholder="-24.89785"
                            >
                        </div>

                        <div class="col-md-6">
                            <label for="encounter-longitude">
                                Longitude
                            </label>
                            <input
                                type="number"
                                id="encounter-longitude"
                                class="form-control"
                                step="any"
                                min="-180"
                                max="180"
                                placeholder="113.63977"
                            >
                        </div>
                    </div>

                    <div
                        id="encounter-coordinate-error"
                        class="text-danger mt-2"
                        role="alert"
                        aria-live="polite"
                    ></div>
                </div>
            </div>
        `;

        mapContainer.parentNode.insertBefore(
            container,
            mapContainer.nextSibling
        );

        const latitudeInput =
            document.getElementById("encounter-latitude");

        const longitudeInput =
            document.getElementById("encounter-longitude");

        const errorElement =
            document.getElementById("encounter-coordinate-error");
        // Validate coordinates before submitting the Admin form.
        const adminForm = latitudeInput.closest("form");

        if (adminForm) {
            adminForm.addEventListener("submit", function (event) {
                const latText = latitudeInput.value.trim();
                const lngText = longitudeInput.value.trim();

                const latitude = Number(latText);
                const longitude = Number(lngText);

                const invalid =
                    !latText ||
                    !lngText ||
                    !Number.isFinite(latitude) ||
                    !Number.isFinite(longitude) ||
                    latitude < -90 ||
                    latitude > 90 ||
                    longitude < -180 ||
                    longitude > 180;

                if (invalid) {
                    event.preventDefault();

                    errorElement.textContent =
                        "Please enter valid GPS coordinates before saving.";

                    latitudeInput.focus();
                }
            });
        }
        function getMarker() {
            const layers = field.drawnItems.getLayers();

            return layers.find(function (layer) {
                return layer instanceof L.Marker;
            }) || null;
        }

        // Synchronise coordinate inputs from the map marker.
        function updateInputsFromMarker() {
            const marker = getMarker();

            if (!marker) {
                latitudeInput.value = "";
                longitudeInput.value = "";
                return;
            }

            const position = marker.getLatLng();

            latitudeInput.value = position.lat;
            longitudeInput.value = position.lng;

            errorElement.textContent = "";
        }

        // Synchronise the map marker and existing where field.
        function updateMarkerFromInputs() {
            const latText = latitudeInput.value.trim();
            const lngText = longitudeInput.value.trim();

            // Do not save incomplete coordinates.
            if (!latText || !lngText) {
                return;
            }

            const latitude = Number(latText);
            const longitude = Number(lngText);

            if (
                !Number.isFinite(latitude) ||
                !Number.isFinite(longitude) ||
                latitude < -90 ||
                latitude > 90 ||
                longitude < -180 ||
                longitude > 180
            ) {
                errorElement.textContent =
                    "Please enter valid latitude and longitude.";
                return;
            }

            errorElement.textContent = "";

            let marker = getMarker();

            if (marker) {
                marker.setLatLng([latitude, longitude]);
            } else {
                marker = L.marker([latitude, longitude]);
                field.drawnItems.addLayer(marker);
            }

            // Persist the marker geometry into the original
            // Encounter.where hidden textarea.
            field.store.save(field.drawnItems);

            // Move the map to the exact coordinates.
            map.panTo([latitude, longitude]);
        }

        latitudeInput.addEventListener(
            "change",
            updateMarkerFromInputs
        );

        longitudeInput.addEventListener(
            "change",
            updateMarkerFromInputs
        );

        // Leaflet FieldStore is called after marker creation,
        // editing and deletion. Reuse it to keep inputs in sync.
        const originalSave = field.store.save.bind(field.store);

        field.store.save = function (layer) {
            originalSave(layer);
            updateInputsFromMarker();
        };

        // Populate existing Encounter coordinates on page load.
        updateInputsFromMarker();
    }

    function installLeafletHook() {
        if (
            !window.L ||
            !L.GeometryField ||
            !L.GeometryField.prototype
        ) {
            return false;
        }

        const prototype = L.GeometryField.prototype;

        if (prototype._encounterCoordinatesInstalled) {
            return true;
        }

        prototype._encounterCoordinatesInstalled = true;

        const originalAddTo = prototype.addTo;

        prototype.addTo = function (map) {
            const result = originalAddTo.call(this, map);

            initialiseCoordinates(this);

            return result;
        };

        return true;
    }

    function initialise() {
        if (installLeafletHook()) {
            return;
        }

        // Wait briefly if Leaflet has not finished loading.
        let attempts = 0;

        const timer = window.setInterval(function () {
            attempts += 1;

            if (installLeafletHook() || attempts >= 100) {
                window.clearInterval(timer);
            }
        }, 50);
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initialise);
    } else {
        initialise();
    }
})();