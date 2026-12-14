export const clearStoredAuth = () => {
  localStorage.removeItem('access_token');
  localStorage.removeItem('refresh_token');
  localStorage.removeItem('demo_mode');
};

export const getValidStoredAccessToken = () => {
  const token = localStorage.getItem('access_token');
  if (!token) {
    clearStoredAuth();
    return null;
  }

  try {
    const parts = token.split('.');
    if (parts.length === 3) {
      const payload = JSON.parse(
        decodeURIComponent(
          atob(parts[1].replace(/-/g, '+').replace(/_/g, '/'))
            .split('')
            .map((character) => `%${character.charCodeAt(0).toString(16).padStart(2, '0')}`)
            .join(''),
        ),
      );
      if (
        typeof payload.exp === 'number'
        && Date.now() >= payload.exp * 1000
      ) {
        clearStoredAuth();
        return null;
      }
    }
  } catch {
    // El token será validado por el servidor; nunca se permite activar modo demo por defecto.
  }

  return token;
};
