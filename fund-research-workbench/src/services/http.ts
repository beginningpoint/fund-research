import axios from 'axios';

// Confirm the base URL and response schema against the team's OpenAPI YAML.
// Do not put secrets in VITE_* variables: they are exposed in browser bundles.
export const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api/v1',
  timeout: 15_000,
});
