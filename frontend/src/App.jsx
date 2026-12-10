import { lazy } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import AppLayout from "./layouts/AppLayout";
import { RequireRole, RootRedirect } from "./components/RouteGuards";
import Login from "./pages/auth/Login";
import ForgotPassword from "./pages/auth/ForgotPassword";
import ResetPassword from "./pages/auth/ResetPassword";
import Privacy from "./pages/auth/Privacy";
import { NotFound, Unauthorized } from "./pages/auth/Simple";

// Shared
const Notifications = lazy(() => import("./pages/shared/Notifications"));
const Profile = lazy(() => import("./pages/shared/Profile"));
const Reports = lazy(() => import("./pages/shared/Reports"));

// Lecturer
const LecturerDashboard = lazy(() => import("./pages/lecturer/Dashboard"));
const LecturerCourses = lazy(() => import("./pages/lecturer/Courses"));
const CourseDetail = lazy(() => import("./pages/lecturer/CourseDetail"));
const LecturerSessions = lazy(() => import("./pages/lecturer/Sessions"));
const SessionLive = lazy(() => import("./pages/lecturer/SessionLive"));
const LecturerRecords = lazy(() => import("./pages/lecturer/AttendanceHistory"));
const LecturerCorrections = lazy(() => import("./pages/lecturer/Corrections"));
const LecturerAnnouncements = lazy(() => import("./pages/lecturer/Announcements"));

// Student
const StudentDashboard = lazy(() => import("./pages/student/Dashboard"));
const StudentScan = lazy(() => import("./pages/student/Scan"));
const StudentCourses = lazy(() => import("./pages/student/Courses"));
const StudentHistory = lazy(() => import("./pages/student/History"));
const StudentStatistics = lazy(() => import("./pages/student/Statistics"));
const StudentCorrections = lazy(() => import("./pages/student/Corrections"));

// Admin & Academic
const Calendar = lazy(() => import("./pages/admin/Calendar"));
const Departments = lazy(() => import("./pages/admin/Departments"));
const Programmes = lazy(() => import("./pages/admin/Programmes"));
const Courses = lazy(() => import("./pages/admin/Courses"));
const Students = lazy(() => import("./pages/admin/Students"));
const Lecturers = lazy(() => import("./pages/admin/Lecturers"));
const Enrolments = lazy(() => import("./pages/admin/Enrolments"));
const AdminDashboard = lazy(() => import("./pages/admin/Dashboard"));
const AdminAnalytics = lazy(() => import("./pages/admin/Analytics"));
const AdminUsers = lazy(() => import("./pages/admin/Users"));
const AdminSessions = lazy(() => import("./pages/admin/Sessions"));
const AdminAttendance = lazy(() => import("./pages/admin/Attendance"));
const AdminCorrections = lazy(() => import("./pages/admin/Corrections"));
const AdminAnnouncements = lazy(() => import("./pages/admin/Announcements"));
const AdminAuditLogs = lazy(() => import("./pages/admin/AuditLogs"));
const AdminSettings = lazy(() => import("./pages/admin/Settings"));

// Academic Administrator
const AcademicDashboard = lazy(() => import("./pages/academic/Dashboard"));

// Privacy / Audit Reviewer
const AuditDashboard = lazy(() => import("./pages/audit/AuditDashboard"));
const AuditReviewerLogs = lazy(() => import("./pages/audit/AuditLogs"));
const RecordRevisions = lazy(() => import("./pages/audit/RecordRevisions"));

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<RootRedirect />} />
      <Route path="/login" element={<Login />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route path="/privacy" element={<Privacy />} />
      <Route path="/unauthorized" element={<Unauthorized />} />

      {/* Super Administrator Area */}
      <Route path="/admin" element={<RequireRole roles={["SUPER_ADMIN"]} />}>
        <Route element={<AppLayout areaKey="admin" />}>
          <Route index element={<AdminDashboard />} />
          <Route path="analytics" element={<AdminAnalytics />} />
          <Route path="calendar" element={<Calendar />} />
          <Route path="departments" element={<Departments />} />
          <Route path="programmes" element={<Programmes />} />
          <Route path="courses" element={<Courses />} />
          <Route path="students" element={<Students />} />
          <Route path="lecturers" element={<Lecturers />} />
          <Route path="enrolments" element={<Enrolments />} />
          <Route path="users" element={<AdminUsers />} />
          <Route path="sessions" element={<AdminSessions basePath="/admin" />} />
          <Route path="attendance" element={<AdminAttendance />} />
          <Route path="corrections" element={<AdminCorrections />} />
          <Route path="announcements" element={<AdminAnnouncements />} />
          <Route path="reports" element={<Reports />} />
          <Route path="audit-logs" element={<AdminAuditLogs />} />
          <Route path="settings" element={<AdminSettings />} />
          <Route path="notifications" element={<Notifications />} />
          <Route path="profile" element={<Profile />} />
          <Route path="*" element={<Navigate to="/admin" replace />} />
        </Route>
      </Route>

      {/* Academic Administrator Area */}
      <Route path="/academic" element={<RequireRole roles={["ACADEMIC_ADMIN", "SUPER_ADMIN"]} />}>
        <Route element={<AppLayout areaKey="academic" />}>
          <Route index element={<AcademicDashboard />} />
          <Route path="calendar" element={<Calendar />} />
          <Route path="departments" element={<Departments />} />
          <Route path="programmes" element={<Programmes />} />
          <Route path="courses" element={<Courses />} />
          <Route path="students" element={<Students />} />
          <Route path="lecturers" element={<Lecturers />} />
          <Route path="enrolments" element={<Enrolments />} />
          <Route path="sessions" element={<AdminSessions basePath="/academic" />} />
          <Route path="attendance" element={<AdminAttendance />} />
          <Route path="corrections" element={<AdminCorrections />} />
          <Route path="announcements" element={<AdminAnnouncements />} />
          <Route path="reports" element={<Reports />} />
          <Route path="notifications" element={<Notifications />} />
          <Route path="profile" element={<Profile />} />
          <Route path="*" element={<Navigate to="/academic" replace />} />
        </Route>
      </Route>

      {/* Lecturer Area */}
      <Route path="/lecturer" element={<RequireRole roles={["LECTURER"]} />}>
        <Route element={<AppLayout areaKey="lecturer" />}>
          <Route index element={<LecturerDashboard />} />
          <Route path="courses" element={<LecturerCourses />} />
          <Route path="courses/:id" element={<CourseDetail />} />
          <Route path="sessions" element={<LecturerSessions />} />
          <Route path="sessions/:id/live" element={<SessionLive />} />
          <Route path="attendance" element={<LecturerRecords />} />
          <Route path="corrections" element={<LecturerCorrections />} />
          <Route path="announcements" element={<LecturerAnnouncements />} />
          <Route path="reports" element={<Reports />} />
          <Route path="notifications" element={<Notifications />} />
          <Route path="profile" element={<Profile />} />
          <Route path="*" element={<Navigate to="/lecturer" replace />} />
        </Route>
      </Route>

      {/* Student Area */}
      <Route path="/student" element={<RequireRole roles={["STUDENT"]} />}>
        <Route element={<AppLayout areaKey="student" />}>
          <Route index element={<StudentDashboard />} />
          <Route path="scan" element={<StudentScan />} />
          <Route path="courses" element={<StudentCourses />} />
          <Route path="history" element={<StudentHistory />} />
          <Route path="statistics" element={<StudentStatistics />} />
          <Route path="corrections" element={<StudentCorrections />} />
          <Route path="notifications" element={<Notifications />} />
          <Route path="profile" element={<Profile />} />
          <Route path="*" element={<Navigate to="/student" replace />} />
        </Route>
      </Route>

      {/* Privacy / Audit Reviewer Area */}
      <Route path="/audit" element={<RequireRole roles={["AUDIT_REVIEWER", "SUPER_ADMIN"]} />}>
        <Route element={<AppLayout areaKey="audit" />}>
          <Route index element={<AuditDashboard />} />
          <Route path="logs" element={<AuditReviewerLogs />} />
          <Route path="revisions" element={<RecordRevisions />} />
          <Route path="reports" element={<Reports />} />
          <Route path="notifications" element={<Notifications />} />
          <Route path="profile" element={<Profile />} />
          <Route path="*" element={<Navigate to="/audit" replace />} />
        </Route>
      </Route>

      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
