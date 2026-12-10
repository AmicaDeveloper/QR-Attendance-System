import { NavLink } from "react-router-dom";
import {
  Bell,
  BookOpen,
  Camera,
  FileBarChart,
  FolderClock,
  History,
  LayoutDashboard,
  QrCode,
  Users,
} from "lucide-react";
import { useScrollDirection } from "../hooks/useScrollDirection";

export default function MobileBottomNav({ areaKey, unread = 0 }) {
  const isVisible = useScrollDirection();

  // Define 4 specialized mobile tabs per role, positioning the primary action (e.g. Camera / QR) in the center
  const getTabs = () => {
    switch (areaKey) {
      case "student":
        return [
          { to: "/student", label: "Home", icon: LayoutDashboard, end: true },
          { to: "/student/history", label: "History", icon: History },
          {
            to: "/student/scan",
            label: "Camera",
            icon: Camera,
            isCenter: true,
          },
          {
            to: "/student/notifications",
            label: "Alerts",
            icon: Bell,
            badge: unread > 0 ? (unread > 99 ? "99+" : unread) : null,
          },
        ];

      case "lecturer":
        return [
          { to: "/lecturer", label: "Home", icon: LayoutDashboard, end: true },
          { to: "/lecturer/courses", label: "Courses", icon: BookOpen },
          {
            to: "/lecturer/sessions",
            label: "Live QR",
            icon: QrCode,
            isCenter: true,
          },
          { to: "/lecturer/attendance", label: "Records", icon: FolderClock },
        ];

      case "academic":
        return [
          { to: "/academic", label: "Home", icon: LayoutDashboard, end: true },
          { to: "/academic/students", label: "Students", icon: Users },
          {
            to: "/academic/sessions",
            label: "Sessions",
            icon: QrCode,
            isCenter: true,
          },
          { to: "/academic/reports", label: "Reports", icon: FileBarChart },
        ];

      case "admin":
      default:
        return [
          { to: "/admin", label: "Home", icon: LayoutDashboard, end: true },
          { to: "/admin/users", label: "Users", icon: Users },
          {
            to: "/admin/sessions",
            label: "Sessions",
            icon: QrCode,
            isCenter: true,
          },
          { to: "/admin/reports", label: "Reports", icon: FileBarChart },
        ];
    }
  };

  const tabs = getTabs();

  return (
    <nav
      className={`mobile-bottom-nav ${isVisible ? "nav-visible" : "nav-hidden"}`}
      aria-label="Mobile navigation"
    >
      <div className="mobile-nav-inner">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const isHome = tab.label === "Home";
          const isCamera = tab.label === "Camera" || tab.isCenter;
          if (tab.isCenter) {
            return (
              <NavLink
                key={tab.to}
                to={tab.to}
                end={tab.end}
                className={({ isActive }) =>
                  `mobile-nav-item mobile-nav-center ${isCamera ? "mobile-nav-camera" : ""} ${isActive ? "active" : ""}`
                }
                aria-label={tab.label}
              >
                <div className="center-btn-bubble">
                  <Icon size={24} aria-hidden="true" />
                </div>
                <span className="mobile-nav-label center-label">{tab.label}</span>
              </NavLink>
            );
          }

          return (
            <NavLink
              key={tab.to}
              to={tab.to}
              end={tab.end}
              className={({ isActive }) =>
                `mobile-nav-item ${isHome ? "mobile-nav-home" : ""} ${isActive ? "active" : ""}`
              }
            >
              <div className="nav-icon-wrapper">
                <Icon size={20} aria-hidden="true" />
                {tab.badge && <span className="mobile-badge">{tab.badge}</span>}
              </div>
              <span className="mobile-nav-label">{tab.label}</span>
            </NavLink>
          );
        })}
      </div>
    </nav>
  );
}
