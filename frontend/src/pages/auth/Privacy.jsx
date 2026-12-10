import { Link } from "react-router-dom";
import AuthShell from "./AuthShell";

export default function Privacy() {
  return (
    <AuthShell title="Privacy notice (draft)" subtitle="How this proposed system handles personal data.">
      <div className="stack" style={{ textAlign: "left" }}>
        <p className="muted">This draft describes what the proposed system does. It has not been reviewed by Kampala University or against the Data Protection and Privacy Act, 2019 and its Regulations, 2021. The institution must complete and approve it before real use.</p>
        <h2>What is collected</h2>
        <ul>
          <li>Account details: name, email, telephone, role, registration or staff number, programme and department.</li>
          <li>Attendance records: course, session, status, time recorded by the server, and how it was recorded (QR scan, manual entry or system).</li>
          <li>Records of changes and requests: who changed attendance, when and why, and correction requests with their reasons.</li>
          <li>Security and audit logs: sign-in attempts, important actions, IP address and time.</li>
          <li>In-app notifications about attendance.</li>
        </ul>
        <h2>What is not collected</h2>
        <p>No location (GPS), device identifiers, biometrics, photos, or camera images. The camera is used on your device only to read the QR code and is not recorded or uploaded.</p>
        <h2>Important limits</h2>
        <p>A QR scan shows that your account submitted a valid code. It is not proof of physical presence. Lecturers can record attendance manually for students who cannot scan, and you can ask for a correction at any time within the correction period.</p>
        <h2>Who can see your attendance</h2>
        <p>You see your own records. Lecturers see students of the courses they teach. Academic administrators see their departments. Administrators and the privacy reviewer have wider access, and their actions are logged.</p>
        <h2>How long data is kept</h2>
        <p>Defaults in this proposal: scan-attempt logs 180 days, QR code hashes 30 days, notifications 365 days, report files 24 hours. Attendance records, correction history and audit logs are kept until the institution sets a retention rule.</p>
        <h2>Your rights and contacts</h2>
        <p>You may ask to see or correct your data. Use the correction request feature for attendance, or contact the institution's data protection officer: <strong>[contact details to be supplied by the institution]</strong>. Hosting and processor arrangements: <strong>[to be documented by the institution]</strong>.</p>
        <p><Link to="/login">Back</Link></p>
      </div>
    </AuthShell>
  );
}
