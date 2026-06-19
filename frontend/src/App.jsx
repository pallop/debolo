import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import RutaProtegida from "./components/RutaProtegida";
import Layout from "./components/Layout";
import Login from "./pages/Login";
import Fichaje from "./pages/Fichaje";
import Personal from "./pages/Personal";
import Material from "./pages/Material";
import Irregularidades from "./pages/Irregularidades";
import Calendario from "./pages/Calendario";

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />

          <Route
            element={
              <RutaProtegida>
                <Layout />
              </RutaProtegida>
            }
          >
            <Route path="/fichaje" element={<Fichaje />} />
            <Route path="/calendario" element={<Calendario />} />
            <Route path="/personal" element={<Personal />} />
            <Route path="/material" element={<Material />} />
            <Route path="/irregularidades" element={<Irregularidades />} />
          </Route>

          <Route path="/" element={<Navigate to="/calendario" replace />} />
          <Route path="*" element={<Navigate to="/calendario" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
