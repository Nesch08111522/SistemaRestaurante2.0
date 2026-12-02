class AppController {
    constructor() {
        this.state = {
            restaurants: [],
            filteredRestaurants: [],
            currentView: 'grid',
            favorites: [],
            user: null,
            theme: document.documentElement.dataset.theme || 'dark'
        };
        this.elements = {};
        this.init();
    }
    init() {
        this.elements = {
            resultsGrid: document.getElementById('resultsGrid'),
            resultsCount: document.getElementById('resultsCount'),
            searchForm: document.getElementById('search-form'),
            themeToggle: document.getElementById('themeToggle'),
            locationBtn: document.getElementById('locationBtn'),
            loadMoreBtn: document.getElementById('loadMoreBtn'),
            recommendationBtn: document.getElementById('recommendationBtn'),
            recommendationModal: document.getElementById('recommendationModal'),
            recommendationForm: document.getElementById('recommendationForm'),
            notificationBtn: document.getElementById('notificationsBtn'),
            notificationPanel: document.getElementById('notificationPanel'),
            userMenuBtn: document.getElementById('userMenuBtn'),
            userDropdown: document.getElementById('userDropdown')
        };
        this.loadState();
        this.favoritesReady = this.loadFavorites();
        this.bindEvents();
        this.loadRestaurants();
    }
    loadState() {
        this.state.favorites = [];
        try {
        const savedLat = localStorage.getItem('userLat');
        const savedLng = localStorage.getItem('userLng');
        if (savedLat && savedLng) {
            this.state.userLocation = { lat: parseFloat(savedLat), lng: parseFloat(savedLng) };
        }
        } catch (_) { /* Storage may be blocked; browsing still works. */ }
    }
    saveState() {
        document.querySelectorAll('.fav-btn').forEach(button => {
            const id = Number(button.dataset.restaurantId || button.closest('[data-id]')?.dataset.id);
            const active = this.state.favorites.includes(id);
            button.classList.toggle('active', active);
            button.setAttribute('aria-pressed', String(active));
            const icon = button.querySelector('.fa-heart');
            icon?.classList.toggle('fas', active);
            icon?.classList.toggle('far', !active);
        });
    }
    bindEvents() {
        this.elements.locationBtn?.addEventListener('click', () => this.getUserLocation());
        this.elements.loadMoreBtn?.addEventListener('click', () => this.loadMoreRestaurants());
        this.elements.recommendationBtn?.addEventListener('click', (e) => {
            e.preventDefault();
            window.search?.cancelPending();
            this.getRecommendations(document.getElementById('forest-query')?.value, document.getElementById('resultsGrid'));
            document.getElementById('explorar')?.scrollIntoView({behavior:'smooth', block:'start'});
        });
        document.querySelector('.close-modal')?.addEventListener('click', () => this.closeRecommendationModal());
        this.elements.recommendationForm?.addEventListener('submit', (e) => {
            e.preventDefault();
            this.getRecommendations();
        });
        this.elements.notificationBtn?.addEventListener('click', () => this.toggleNotifications());
        this.elements.userMenuBtn?.addEventListener('click', (e) => {
            e.stopPropagation();
            this.elements.userDropdown?.classList.toggle('show');
        });
        document.addEventListener('click', () => this.elements.userDropdown?.classList.remove('show'));
        document.querySelectorAll('.filter-chip').forEach(chip => {
            chip.addEventListener('click', () => this.applyFilter(chip));
        });
        document.querySelectorAll('.view-btn').forEach(btn => {
            btn.addEventListener('click', () => this.changeView(btn.dataset.view));
        });
    }
    loadRestaurants() {
        if (typeof RESTAURANTS_DATA !== 'undefined') {
            this.state.restaurants = RESTAURANTS_DATA.map(r => window.ForestProcessor?.restaurant(r) || r);
            this.state.filteredRestaurants = this.state.restaurants;
            this.renderRestaurants();
        }
    }
    renderRestaurants() {
        const grid = this.elements.resultsGrid;
        if (!grid) return;
        if (this.state.filteredRestaurants.length === 0) {
            if (this.elements.resultsCount) this.elements.resultsCount.textContent = '0 restaurantes encontrados';
            grid.innerHTML = `<div class="empty-state"><i class="fas fa-utensils"></i><h3>No encontramos restaurantes</h3><p>Intenta con otros filtros.</p></div>`;
            return;
        }
        const visible = this.state.filteredRestaurants.slice(0, 12);
        grid.innerHTML = visible.map(r => this.renderRestaurantCard(r)).join('');
        if (this.elements.resultsCount) {
            this.elements.resultsCount.textContent = `${this.state.filteredRestaurants.length} restaurantes encontrados`;
        }
    }
    renderRestaurantCard(restaurant) {
        if (document.body.classList.contains('sr-discover') && window.ForestUI) {
            return window.ForestUI.renderRestaurantCard(restaurant, this.state.favorites, typeof MONEDA !== 'undefined' ? MONEDA : 'S/');
        }
        if (!Number.isSafeInteger(Number(restaurant.id))) return "";
        const esc = window.escapeDisplayText;
        return `<div class="restaurant-card" data-id="${Number(restaurant.id)}"><div class="card-content"><h3>${esc(restaurant.name)}</h3></div></div>`;
    }
    applyFilter(chip) {
        document.querySelectorAll('.filter-chip').forEach(c => c.classList.remove('active'));
        chip.classList.add('active');
        this.state.filteredRestaurants = this.state.restaurants.filter(r => !chip.dataset.category || String(r.category_id) === String(chip.dataset.category));
        this.renderRestaurants();
    }
    changeView(view) { this.state.currentView = view; }
    openRecommendationModal() {
        const modal = this.elements.recommendationModal;
        if (modal) { modal.style.display = 'flex'; modal.classList.add('show'); }
    }
    closeRecommendationModal() {
        const modal = this.elements.recommendationModal;
        if (modal) { modal.style.display = 'none'; modal.classList.remove('show'); }
    }
    async getRecommendations(text, target) {
        const query = (text || '').trim();
        const resultBox = target;
        if (!query) { if (resultBox) resultBox.textContent = 'Escribe qué deseas buscar.'; return; }
        if (resultBox) resultBox.textContent = 'Buscando en el catálogo actual…';
        try {
            const headers = { 'Content-Type': 'application/json', 'X-CSRFToken': document.querySelector('meta[name="csrf-token"]')?.content || '' };
            const interpreted = await fetch('/descubrir/api/ai/interpret', {
                method: 'POST', headers, body: JSON.stringify({query})
            });
            const interpretation = interpreted.headers.get('Content-Type')?.includes('application/json') ? await interpreted.json() : null;
            if (!interpreted.ok || !interpretation?.success) throw new Error(interpretation?.error || 'No se pudo interpretar tu búsqueda.');
            const filters = interpretation.interpretacion || {};
            let restaurantMatches = [];
            if (resultBox === this.elements.resultsGrid) {
                const params = new URLSearchParams({q: query});
                const formData = new FormData(this.elements.searchForm);
                ['min_price','max_price','plato_categoria','tipo_comida','dieta','alergeno','alergeno_modo'].forEach(key => { const value=formData.get(key); if(value && (key !== 'alergeno' || formData.get('alergeno_modo'))) params.set(key,value); });
                const matchesResponse = await fetch('/descubrir/api/restaurants?' + params);
                if (matchesResponse.ok) restaurantMatches = (await matchesResponse.json()).restaurantes || [];
            }
            const data = {contexto: query, preferencias: filters.preferencias || [], restricciones: filters.restricciones || [], alergenos: filters.alergenos || [], max_price: filters.max_price, delivery: filters.delivery === true, abierto_ahora: filters.abierto_ahora === true};
            if (resultBox === this.elements.resultsGrid && this.elements.searchForm) {
                const formData = new FormData(this.elements.searchForm), selected = {};
                ['min_price','max_price','plato_categoria','tipo_comida','dieta','alergeno','alergeno_modo'].forEach(key => { const value=formData.get(key); if(value && (key !== 'alergeno' || formData.get('alergeno_modo'))) selected[key]=value; });
                data.filters = selected;
                if(selected.dieta && selected.dieta !== 'sin lactosa orientativa') data.restricciones = [...new Set([...data.restricciones, selected.dieta])];
            }
            if (filters.cerca && this.state.userLocation) data.ubicacion = {latitud: this.state.userLocation.lat, longitud: this.state.userLocation.lng};
            const response = await fetch('/descubrir/api/recommend', {
                method: 'POST',
                headers,
                body: JSON.stringify(data)
            });
            const contentType = response.headers.get('Content-Type') || '';
            const result = contentType.includes('application/json') ? await response.json().catch(() => null) : null;
            if (!result) {
                if (response.redirected || response.status === 401) throw new Error('Tu sesión expiró. Inicia sesión nuevamente.');
                throw new Error(`El servidor devolvió una respuesta no válida (${response.status}). Revisa el registro del servidor.`);
            }
            if (!response.ok || !result.success) throw new Error(result.error || 'No se pudieron obtener recomendaciones.');
            const items = result.recomendacion?.items || [];
            if (data.restricciones.length || data.alergenos.length || data.max_price != null || data.delivery || data.abierto_ahora) {
                const allowed = new Set((result.recomendacion?.candidatos || []).map(item => item.id_restaurante));
                restaurantMatches = restaurantMatches.filter(restaurant => allowed.has(restaurant.id_restaurante));
            }
            if (!items.length && !restaurantMatches.length) { if (resultBox) resultBox.textContent = result.recomendacion?.razon || 'No encontramos coincidencias disponibles.'; return; }
            if (resultBox) {
                const escape = value => String(value || '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
                const candidates = result.recomendacion?.candidatos || [];
                resultBox.innerHTML = restaurantMatches.map(r => this.renderRestaurantCard(window.ForestProcessor?.restaurant(r) || r)).join('') + `<div class="recommended-dishes">${items.map(item => { const dish = candidates.find(c => c.id === item.id) || {}; const photo = /^\/ar\/recursos\/\d+\/foto$/.test(dish.foto_url || '') ? `<img src="${escape(dish.foto_url)}" alt="${escape(item.nombre)}" loading="lazy" onerror="this.hidden=true">` : ''; const order = Number.isInteger(dish.id_restaurante) && Number.isInteger(dish.id) ? `/mercado/nuevo?restaurante_id=${dish.id_restaurante}&amp;plato_id=${dish.id}` : '/mercado/'; return `<article class="recommended-dish">${photo}<div><h3>${escape(item.nombre)}</h3><p>${escape(item.restaurante)}</p><strong>S/ ${escape(dish.precio)}</strong><p><a href="${order}">Pedir este plato</a> · <a href="/mercado/">Ir al mercado</a></p></div></article>`; }).join('')}</div>`;
                if (data.alergenos.length || data.restricciones.some(item => item.startsWith('sin '))) {
                    const warning = document.createElement('p');
                    warning.textContent = 'Información declarada por el negocio: confirma ingredientes y contaminación cruzada antes de pedir.';
                    resultBox.append(warning);
                }
            }
        } catch (error) {
            console.error('Error en recomendación:', error);
            if (resultBox) resultBox.textContent = error.message || 'Error al obtener recomendaciones.';
        }
    }
    getUserLocation() {
        if (this.locationRequest) return this.locationRequest;
        const button = this.elements.locationBtn;
        const status = document.getElementById('geo-status');
        const report = message => { if (status) status.textContent = message; };
        if (!window.isSecureContext || !navigator.geolocation) {
            report('La ubicación requiere HTTPS o localhost.');
            return Promise.resolve(null);
        }
        if (button) button.disabled = true;
        report('Buscando tu ubicación…');
        this.locationRequest = new Promise((resolve, reject) => {
            navigator.geolocation.getCurrentPosition(resolve, reject, {enableHighAccuracy:false, maximumAge:60000, timeout:20000});
        }).then(position => {
            const coords = {lat:position.coords.latitude, lng:position.coords.longitude, accuracy:position.coords.accuracy};
            this.state.userLocation = coords;
            this.saveUserLocation(coords);
            report('Ubicación encontrada.');
            if (window.mapGL) window.mapGL.showPosition(coords.lat, coords.lng);
            else this.centerMap(coords.lat, coords.lng);
            return coords;
        }, error => {
            report('Ubicación no disponible.');
            return null;
        }).finally(() => {
            if (button) button.disabled = false;
            this.locationRequest = null;
        });
        return this.locationRequest;
    }
    saveUserLocation(coords) {
        try {
            localStorage.setItem('userLat', coords.lat);
            localStorage.setItem('userLng', coords.lng);
        } catch (e) { console.error(e); }
    }
    updateMapMarkers(restaurants) {
        if (typeof window.updateMarkers === 'function') window.updateMarkers(restaurants);
    }
    centerMap(lat, lng) {
        if (typeof window.centerMap === 'function') window.centerMap(lat, lng);
    }
    toggleNotifications() {
        const panel = this.elements.notificationPanel;
        if (panel) {
            const isVisible = panel.style.display === 'block';
            panel.style.display = isVisible ? 'none' : 'block';
        }
    }
    showFavoriteNotice(message, login = false) {
        let notice = document.getElementById('favorite-notice');
        if (!notice) {
            notice = document.createElement('div');
            notice.id = 'favorite-notice';
            notice.className = 'sr-toast-container sr-favorite-notice';
            notice.setAttribute('role', 'status');
            notice.setAttribute('aria-live', 'polite');
            document.body.append(notice);
        }
        const toast = document.createElement('div');
        toast.className = 'sr-toast';
        const text = document.createElement('span');
        text.textContent = message;
        toast.append(text);
        if (login) {
            const link = document.createElement('a');
            const url = new URL(window.FAVORITES_CONFIG.loginUrl, location.origin);
            url.searchParams.set('next', location.pathname + location.search);
            link.href = url.href;
            link.textContent = 'Iniciar sesión';
            toast.append(link);
        }
        const close = document.createElement('button');
        close.type = 'button';
        close.textContent = '×';
        close.setAttribute('aria-label', 'Cerrar aviso');
        close.addEventListener('click', () => notice.replaceChildren());
        toast.append(close);
        notice.replaceChildren(toast);
    }
    async favoriteRequest(url, options = {}) {
        const response = await fetch(url, {
            credentials: 'same-origin', ...options,
            headers: {'Accept': 'application/json', 'Content-Type': 'application/json',
                'X-CSRFToken': document.querySelector('meta[name="csrf-token"]')?.content || ''}
        });
        if (response.status === 401 || response.redirected) {
            const error = new Error('Inicia sesión para guardar restaurantes en favoritos.');
            error.login = true;
            throw error;
        }
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) throw new Error(data?.error || 'No se pudo actualizar tus favoritos. Inténtalo nuevamente.');
        return data;
    }
    async loadFavorites() {
        if (!window.FAVORITES_CONFIG?.authenticated) return;
        try {
            const data = await this.favoriteRequest(window.FAVORITES_CONFIG.apiUrl);
            this.state.favorites = data.ids.map(Number);
            this.favoritesError = null;
            this.saveState();
        } catch (error) { this.favoritesError = error; }
    }
    async toggleFavorite(id, event) {
        event?.preventDefault();
        event?.stopPropagation();
        if (!window.FAVORITES_CONFIG?.authenticated) {
            this.showFavoriteNotice('Inicia sesión para guardar restaurantes en favoritos.', true);
            return;
        }
        id = Number(id);
        if (!Number.isSafeInteger(id) || id <= 0) return;
        this.pendingFavorites ??= new Set();
        if (this.pendingFavorites.has(id)) return;
        this.pendingFavorites.add(id);
        const button = event?.target?.closest('.fav-btn');
        if (button) button.disabled = true;
        try {
            await this.favoritesReady;
            if (this.favoritesError) await this.loadFavorites();
            if (this.favoritesError) throw this.favoritesError;
            const favorite = !this.state.favorites.includes(id);
            await this.favoriteRequest(`${window.FAVORITES_CONFIG.apiUrl}/${id}`, {
                method: 'PUT', body: JSON.stringify({favorite})
            });
            this.state.favorites = this.state.favorites.filter(value => value !== id);
            if (favorite) this.state.favorites.push(id);
            this.saveState();
            this.showFavoriteNotice(favorite ? 'Restaurante guardado en favoritos.' : 'Restaurante eliminado de favoritos.');
        } catch (error) {
            this.showFavoriteNotice(error.message || 'No se pudo actualizar tus favoritos.', Boolean(error.login));
        } finally {
            this.pendingFavorites.delete(id);
            if (button) button.disabled = false;
        }
    }
}

document.addEventListener('DOMContentLoaded', () => {
    window.app = new AppController();
});
window.toggleFavorite = function(id, event) {
    if (window.app) window.app.toggleFavorite(id, event);
};
