# System Requirements Specification

## 1. Functional Requirements

| ID | Requirement | Description | Priority | Project Partner Decision |
|---|---|---|---|---|
| RF-01 | Access with Four User Profiles | The application distinguishes between employees, coordinators, site managers, and foundation directors, with each profile displaying a different interface upon login. | Critical | Approved |
| RF-02 | Personnel Catalog by Site | The site manager can register their staff, including their name and personnel type (coordinator, lead teacher, assistant, kitchen staff, cleaning staff, or administrative staff). | Critical | Approved |
| RF-03 | Shift Check-in and Check-out | Each employee can register their arrival and departure times, as well as their assigned shift. | Critical | Approved |
| RF-04 | Multiple Employee Attendance Registration | When an entire shift arrives, the site manager or coordinator can register attendance for multiple employees at once instead of repeating the process individually. | Important | Approved |
| RF-05 | Insufficient Staffing Alert | If the number of employees present in a room falls below the required minimum, the application displays an alert. | Important | Approved |
| RF-06 | Absence and Incident Records | Coordinators can register absences, late arrivals, and shift-related incidents involving their staff. | Important | Approved |
| RF-07 | Consolidated Management Dashboard | Foundation directors can access a summary of staffing coverage across multiple sites simultaneously. | Important | Approved |
| RF-08 | Offline Functionality | If the site's Wi-Fi connection fails, attendance registration continues to work normally. Once connectivity is restored, information is automatically synchronized. | Critical | Approved |
| RF-09 | Activity Audit Trail | The system records who entered each attendance record. | Important | Approved |
| RF-10 | Historical Staff Turnover Report | Foundation directors can access a report of staff hires, departures, and absenteeism by site over time. | Desirable | Approved |
| RF-11 | CSV Report Export | Foundation directors and site managers can download CSV reports containing attendance, incidents, absences, and personnel changes. | Desirable | Approved |
| RF-12 | Staff Training Management | Site managers and coordinators can create training courses and monitor employee progress. | Desirable | Approved |
| RF-13 | Training Courses View | Employees can view their pending training courses and review their details. | Desirable | Approved |
| RF-14 | Coordinator Overview | Site managers can view information about their coordinators and the incidents they have registered. | Important | Approved |
| RF-15 | Role Aliases | Site managers can add and modify aliases for different roles within their site. | Desirable | Approved |

### 1.1 Acceptance Criteria

**RF-01 — Access with Four User Profiles**
- An employee, coordinator, site manager, and foundation director can log in using their own credentials.
- Each profile displays the appropriate screens and functionality.

**RF-02 — Personnel Catalog by Site**
- Site managers can register personnel belonging to their site.
- Each record contains the employee's name and personnel type.
- The personnel list accurately reflects who works at the site and their assigned role, without duplicates.

**RF-03 — Shift Check-in and Check-out**
- Each employee can register their arrival time.
- Each employee can register their departure time.
- The corresponding shift is recorded.
- A complete daily attendance record is available at the end of the day.

**RF-04 — Multiple Employee Attendance Registration**
- Site managers or coordinators can register attendance for multiple employees simultaneously.
- Group registration takes less time than registering employees individually.

**RF-05 — Insufficient Staffing Alert**
- When an absence causes the number of employees in a room to fall below the required minimum, a visible alert appears for the coordinator.

**RF-06 — Absence and Incident Records**
- Absences are recorded with their date, employee, and reason.
- Incidents are recorded with their date, the person involved, and the person who registered the incident.
- Records can be consulted afterward.

**RF-07 — Consolidated Management Dashboard**
- Foundation directors can consult staffing coverage across multiple sites.
- They can identify which sites have complete staffing coverage and which do not on a given day.

**RF-08 — Offline Functionality**
- A complete workday can be registered without an internet connection.
- Once connectivity is restored, information is automatically synchronized.
- All records appear complete and without duplicates.

**RF-09 — Activity Audit Trail**
- Each attendance record retains information about who registered it.
- Foundation directors can consult who registered a record and when.

**RF-10 — Historical Staff Turnover Report**
- Foundation directors can consult staff hires, departures, and absenteeism by site.
- A readable report covering staff turnover for the previous month can be generated.

**RF-11 — CSV Report Export**
- Foundation directors and site managers can download CSV reports.
- Reports include attendance, incidents, absences, and personnel changes.
- Information is presented in a readable format.

**RF-12 — Staff Training Management**
- Site managers and coordinators can create training courses.
- Courses include dates, deadlines, and assignments for employees who are required to complete them.
- Employee progress can be monitored.

**RF-13 — Training Courses View**
- Employees can consult their pending training courses.
- Employees can review the details of each course.

**RF-14 — Coordinator Overview**
- Site managers can consult a list of their coordinators.
- They can view the incidents registered by each coordinator.

**RF-15 — Role Aliases**
- Site managers can add and modify aliases for the Site Manager and Coordinator roles.
- Aliases are reflected in the corresponding role views and in the Director views.

---

## 2. Non-Functional Requirements

| ID | Requirement | Description | Priority |
|---|---|---|---|
| RNF-01 | Usability | The application must provide a simple and intuitive interface that allows coordinators to perform essential operations without requiring technical knowledge. | Critical |
| RNF-02 | Performance | The application must respond quickly during essential operations, such as registering attendance, consulting personnel, and switching between screens. | Critical |
| RNF-03 | Offline Operation | The application must allow employees to register check-ins and check-outs even when the device has no internet connection. | Critical |
| RNF-04 | Data Synchronization | The application must automatically synchronize locally stored information when the internet connection is restored. | Important |
| RNF-05 | Access Security | The application must protect access through authentication and restrict information and functionality according to user roles. | Important |
| RNF-06 | Data Integrity | The system must maintain consistent attendance information, preventing incomplete or duplicate records. | Important |
| RNF-07 | Android Compatibility | The application must be installable and operate correctly on the Android devices used during project testing. | Important |
| RNF-08 | Scalability | The application must be designed to handle information from more than 60 Foundation sites without affecting consolidated data retrieval. | Critical |
| RNF-09 | Maintainability | The source code must be organized and documented to allow another developer to understand, install, and continue its development. | Important |
| RNF-10 | Personal Data Protection and LFPDPPP Compliance | The solution must consider personal data protection in accordance with Mexico's Federal Law on Protection of Personal Data Held by Private Parties (LFPDPPP). | Critical |
| RNF-11 | Secure Infrastructure and Hardware | Devices and infrastructure used to store or process information must be selected and configured with security mechanisms that reduce the risk of unauthorized access, data loss, or data alteration. | Critical |

### 2.1 Acceptance Criteria

**RNF-01 — Usability**
- A coordinator can register an employee's check-in or check-out.
- A coordinator can consult attendance without requiring additional instructions.

**RNF-02 — Performance**
- Essential operations display their results within a maximum of 3 seconds under normal operating conditions.

**RNF-03 — Offline Operation**
- A complete attendance workday can be registered without an internet connection.
- Records remain stored on the devices.

**RNF-04 — Data Synchronization**
- Records created offline are successfully transmitted when internet connectivity is restored.
- No duplicate records appear.

**RNF-05 — Access Security**
- Users without valid credentials cannot access the system.
- Coordinators and foundation directors can only view functionality corresponding to their assigned profiles.

**RNF-06 — Data Integrity**
- Each attendance record correctly preserves the employee, date, time, and corresponding shift.
- No duplicate records are created after synchronization.

**RNF-07 — Android Compatibility**
- The installation package can be installed and opened.
- Essential features operate correctly on the Android devices used for testing.

**RNF-08 — Scalability**
- The system can load simulated data corresponding to at least 60 sites.
- Foundation directors can consult the overall status without errors.

**RNF-09 — Maintainability**
- Another developer can identify the project's main structure.
- Documentation explains the components and instructions required to execute the application.

**RNF-10 — Personal Data Protection and LFPDPPP Compliance**
- The personal data used by the solution is documented.
- The purpose of collecting and processing such data is documented.
- Data protection measures are considered.
- A privacy notice is contemplated.
- Mechanisms for exercising ARCO rights (Access, Rectification, Cancellation, and Opposition) are considered for any future implementation involving real data.

**RNF-11 — Secure Infrastructure and Hardware**
- Android devices and the selected infrastructure implement access authentication.
- Updated operating systems are considered.
- Mechanisms are implemented to prevent unauthorized users from accessing stored information.
- The use of JSON Web Tokens (JWT) is considered.

---

## 3. Use Cases / User Stories

| ID | Base Requirement | Role | Functionality | Purpose |
|---|---|---|---|---|
| HS-01 | RF-01 | Coordinator or Foundation Director | I need to access the system using my own credentials and see a different profile. | So I can access the screens containing the information and options relevant to my role. |
| HS-02 | RF-02 | Site Coordinator | I need to register my staff by specifying their names and personnel types. | So I can maintain a list that accurately reflects who works at the site and their role, without duplicates. |
| HS-03 | RF-03 | Employee | I need to register my arrival time, departure time, and assigned shift. | So a complete attendance record is available at the end of the day. |
| HS-04 | RF-04 | Site Coordinator | I need to register the attendance of multiple employees from the same shift simultaneously. | So I can record attendance faster instead of registering each employee individually. |
| HS-05 | RF-05 | Site Coordinator | I need the application to display a visible alert when an absence leaves a room with fewer employees than required. | So I can identify insufficient staffing in a room. |
| HS-06 | RF-06 | Site Coordinator | I need to register absences, late arrivals, and staff incidents. | So I can maintain a history of absences, the employees involved, and the reasons, which can be consulted later. |
| HS-07 | RF-07 | Foundation Director | I need to consult a summary of staffing coverage across multiple sites from my profile. | So I can monitor staffing coverage without having to visit each site. |
| HS-08 | RF-08 | Site Coordinator | I need to register check-ins and check-outs even when there is no internet connection. | So I can register a complete workday offline and synchronize the records once the internet connection is restored. |
| HS-09 | RF-09 | Foundation Director | I need to consult who registered each attendance record and when it was registered. | So I can identify who entered a record and when, whenever clarification is needed. |
| HS-10 | RF-10 | Foundation Director | I need to consult a historical report of staff hires, departures, and absences. | So I can obtain a simple staff turnover report for the previous month without requesting it from each coordinator. |

---

## 4. Priority Summary

### 4.1 Functional Requirements

| Priority | Quantity | Requirement IDs |
|---|---:|---|
| Critical | 4 | RF-01, RF-02, RF-03, RF-08 |
| Important | 6 | RF-04, RF-05, RF-06, RF-07, RF-09, RF-14 |
| Desirable | 5 | RF-10, RF-11, RF-12, RF-13, RF-15 |
| **Total** | **15** | |

### 4.2 Non-Functional Requirements

| Priority | Quantity | Requirement IDs |
|---|---:|---|
| Critical | 6 | RNF-01, RNF-02, RNF-03, RNF-08, RNF-10, RNF-11 |
| Important | 5 | RNF-04, RNF-05, RNF-06, RNF-07, RNF-09 |
| Desirable | 0 | None |
| **Total** | **11** | |

---

## 5. General Considerations

- The system supports four user profiles: Employee, Coordinator, Site Manager, and Foundation Director.
- The solution must operate on Android devices.
- The application must support offline operation and automatically synchronize data when connectivity is restored.
- The solution must support information from more than 60 sites.
- Security must include authentication, role-based authorization, and personal data protection.
- Implementation must consider compliance with Mexico's LFPDPPP.
- Historical reports and CSV exports must be available to authorized user profiles.
- The architecture and source code must facilitate maintenance and future development.

---

## 6. Source Document Observations

- All 15 functional requirements are marked as **Approved** by the project partner.
- The decision column for the non-functional requirements has not been completed.
- The source document contains 10 user stories (HS-01 through HS-10).
- The documented user stories cover RF-01 through RF-10. No explicit user stories are included for RF-11 through RF-15.
- Requirement priorities and acceptance criteria have been preserved according to the source document.

