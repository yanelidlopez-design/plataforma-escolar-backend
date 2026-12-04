import { createContext, useContext, useState, useEffect } from 'react';
import axios from 'axios';
import { toast } from 'react-toastify';
import axiosInstance from '../api/axiosInstance';

const AuthContext = createContext(null);

/**
 * AuthContext - Gestiona el estado de autenticación JWT del usuario.
 * Proporciona: user, token, isAuthenticated, login, logout, loading.
 */
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [token, setToken] = useState(localStorage.getItem('access_token') || null);
  const [loading, setLoading] = useState(true);

  // Verificar si el token es válido al montar
  useEffect(() => {
    const verifyToken = async () => {
      try {
        if (token) {
          const response = await axiosInstance.get('/core/usuarios/me/', {
            headers: { Authorization: `Bearer ${token}` },
          });
          setUser(response.data);
          if (response.data.rol === 'demo') {
            localStorage.setItem('demo_mode', 'true');
          } else {
            localStorage.removeItem('demo_mode');
          }
        }
      } catch (error) {
        // Token inválido o expirado
        localStorage.removeItem('access_token');
        localStorage.removeItem('refresh_token');
        localStorage.removeItem('demo_mode');
        setToken(null);
        setUser(null);
      } finally {
        setLoading(false);
      }
    };
    verifyToken();
  }, [token]);

  const login = async ({ nombre_usuario, password }) => {
    localStorage.removeItem('demo_mode');
    const response = await axios.post('/api/core/token/', {
      nombre_usuario,
      password,
    });
    const { access, refresh } = response.data;
    localStorage.setItem('access_token', access);
    if (refresh) {
      localStorage.setItem('refresh_token', refresh);
    } else {
      localStorage.removeItem('refresh_token');
    }
    setToken(access);
    setUser(response.data.user || null);
    return response.data;
  };

  const loginDemo = async () => {
    const response = await axios.post('/api/core/demo-login/');
    localStorage.setItem('access_token', response.data.access);
    localStorage.removeItem('refresh_token');
    localStorage.setItem('demo_mode', 'true');
    setToken(response.data.access);
    setUser(response.data.user);
    return response.data;
  };

  const logout = async () => {
    const accessToken = localStorage.getItem('access_token');
    try {
      if (accessToken) {
        await axios.post('/api/core/logout/', {}, {
          headers: { Authorization: `Bearer ${accessToken}` },
        });
      }
    } catch {
      toast.error('No se pudo invalidar la sesión en el servidor.');
    }

    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    localStorage.removeItem('demo_mode');
    setToken(null);
    setUser(null);
  };

  const value = {
    user,
    token,
    isAuthenticated: !!token,
    login,
    loginDemo,
    logout,
    loading,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth debe usarse dentro de un AuthProvider');
  }
  return context;
};