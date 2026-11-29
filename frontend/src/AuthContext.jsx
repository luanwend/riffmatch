import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import { io } from "socket.io-client";
import api from "./api";
import { notificationText } from "./utils";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [socket, setSocket] = useState(null);
  const [unread, setUnread] = useState(0);
  const [toast, setToast] = useState(null);
  const seenEvents = useRef(new Set());
  const userId = user?.id;

  const clearAuth = useCallback(() => {
    setUser(null);
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout");
    } finally {
      clearAuth();
      socket?.disconnect();
    }
  }, [clearAuth, socket]);

  function login(newUser) {
    setUser(newUser);
  }

  useEffect(() => {
    const id = api.interceptors.response.use(
      (res) => res,
      (err) => {
        if (err.response?.status === 401 && user) clearAuth();
        return Promise.reject(err);
      },
    );
    return () => api.interceptors.response.eject(id);
  }, [clearAuth, user]);

  useEffect(() => {
    api
      .get("/auth/session")
      .then((res) => setUser(res.data.user))
      .catch(() => setUser(null))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!userId) {
      setSocket((current) => {
        current?.disconnect();
        return null;
      });
      return;
    }
    api
      .get("/notifications?limit=1")
      .then((res) => setUnread(res.data.unread))
      .catch(() => {});

    const newSocket = io({ withCredentials: true });
    newSocket.on("notification", (notification) => {
      if (notification.event_id) {
        if (seenEvents.current.has(notification.event_id)) return;
        seenEvents.current.add(notification.event_id);
        if (seenEvents.current.size > 1000) {
          seenEvents.current.delete(seenEvents.current.values().next().value);
        }
      }
      setUnread((count) => count + 1);
      setToast(notificationText(notification));
    });
    setSocket(newSocket);

    return () => {
      newSocket.disconnect();
    };
  }, [userId]);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 4000);
    return () => clearTimeout(timer);
  }, [toast]);

  return (
    <AuthContext.Provider
      value={{
        user,
        setUser,
        login,
        logout,
        loading,
        socket,
        unread,
        setUnread,
      }}
    >
      {children}
      {toast && (
        <div className="toast" onClick={() => setToast(null)}>
          🔔 {toast}
        </div>
      )}
    </AuthContext.Provider>
  );
}

// Context hooks intentionally live beside their provider.
// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  return useContext(AuthContext);
}
