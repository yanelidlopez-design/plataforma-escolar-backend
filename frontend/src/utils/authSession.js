export const clearStoredAuth = () => {
  localStorage.removeItem('access_token');
  localStorage.removeItem('refresh_token');
  localStorage.removeItem('demo_mode');
};

export const decodeJwtPayload = (token) => {
  if (!token) {
    return null;
  }

  try {
    const parts = token.split('.');
    if (parts.length !== 3) {
      return null;
    }

    return JSON.parse(
      decodeURIComponent(
        atob(parts[1].replace(/-/g, '+').replace(/_/g, '/'))
          .split('')
          .map((character) => `%${character.charCodeAt(0).toString(16).padStart(2, '0')}`)
          .join(''),
      ),
    );
  } catch {
    return null;
  }
};

export const getStoredTokenClaims = (token = localStorage.getItem('access_token')) => {
  const payload = decodeJwtPayload(token);
  if (!payload) {
    return null;
  }

  return {
    institucion_id: payload.institucion_id ?? 1,
    institucion_nombre:
      payload.institucion_nombre || 'Gestión Académica y Administrativa Escolar',
    es_superadmin: Boolean(payload.es_superadmin),
    rol: payload.rol || null,
  };
};

export const getValidStoredAccessToken = () => {
  const token = localStorage.getItem('access_token');
  if (!token) {
    clearStoredAuth();
    return null;
  }

  const payload = decodeJwtPayload(token);
  if (
    payload
    && typeof payload.exp === 'number'
    && Date.now() >= payload.exp * 1000
  ) {
    clearStoredAuth();
    return null;
  }

  return token;
};
