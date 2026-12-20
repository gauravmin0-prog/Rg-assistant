const RG_API_BY_FRONTEND_HOST = {
  "rg-assistant-web.onrender.com": "https://rg-assistant-api.onrender.com",
  "rg-assistant-web-staging.onrender.com": "https://rg-assistant-api-staging.onrender.com"
};
const rgFrontendHost = window.location.hostname;
window.RG_CONFIG = {
  API_BASE_URL: RG_API_BY_FRONTEND_HOST[rgFrontendHost] || "https://rg-assistant-api-staging.onrender.com"
};
