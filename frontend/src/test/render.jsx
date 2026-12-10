import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AuthProvider } from "../context/AuthContext";
import { BrandingProvider } from "../context/BrandingContext";
import { ToastProvider } from "../context/ToastContext";

export function renderWithProviders(ui, { route = "/", auth = true } = {}) {
  const Inner = auth ? AuthProvider : ({ children }) => children;
  return render(
    <MemoryRouter initialEntries={[route]}>
      <BrandingProvider>
        <ToastProvider><Inner>{ui}</Inner></ToastProvider>
      </BrandingProvider>
    </MemoryRouter>,
  );
}
