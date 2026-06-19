import cv2
import face_recognition
import numpy as np
import pickle
import json
import csv
import os
import pandas as pd
import calendar
from pathlib import Path
from datetime import datetime, timedelta
from tkinter import *
from tkinter import messagebox, simpledialog
from tkinter import ttk
import threading

# ================== CONFIG ==================
ENCODINGS_FILE = "employees.pkl"
ATTENDANCE_FILE = "attendance.csv"
CONFIG_FILE = "config.json"

# Default office hours
DEFAULT_START = "09:00"
DEFAULT_END = "18:00"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_MANAGEMENT_KEY = "key123"

# ================== HELPER FUNCTIONS ==================
def load_config():
    default_config = {
        "start": DEFAULT_START,
        "end": DEFAULT_END,
        "admin_password": DEFAULT_ADMIN_PASSWORD,
        "management_key": DEFAULT_MANAGEMENT_KEY,
    }
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, 'r') as f:
            config = json.load(f)
        default_config.update(config)
    return default_config

def save_config(config):
    with open(CONFIG_FILE, 'w') as f:
        json.dump(config, f)

def load_encodings():
    if os.path.exists(ENCODINGS_FILE):
        with open(ENCODINGS_FILE, 'rb') as f:
            data = pickle.load(f)
            return data.get("encodings", []), data.get("names", [])
    return [], []

def save_encodings(encodings, names):
    with open(ENCODINGS_FILE, 'wb') as f:
        pickle.dump({"encodings": encodings, "names": names}, f)

def parse_employee(employee):
    emp_id, emp_name = employee.split(":", 1)
    return emp_id, emp_name

def get_registered_employees():
    _, names = load_encodings()
    employees = []
    for item in names:
        if ":" in item:
            emp_id, emp_name = parse_employee(item)
            employees.append({"id": emp_id, "name": emp_name})
    return employees


def employee_exists(emp_id):
    return any(employee["id"] == emp_id for employee in get_registered_employees())

def format_remaining_time(delta):
    total_seconds = max(0, int(delta.total_seconds()))
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

def save_monthly_report(month, employee_summary, detailed, daily_status):
    filename = f"monthly_report_{month}.xlsx"
    try:
        with pd.ExcelWriter(filename) as writer:
            employee_summary.to_excel(writer, sheet_name='Employee Summary', index=False)
            detailed.to_excel(writer, sheet_name='Punch Details', index=False)
            daily_status.to_excel(writer, sheet_name='Daily Status', index=False)
        return filename, None
    except ImportError as exc:
        report_dir = Path(f"monthly_report_{month}")
        report_dir.mkdir(exist_ok=True)
        employee_summary.to_csv(report_dir / "employee_summary.csv", index=False)
        detailed.to_csv(report_dir / "punch_details.csv", index=False)
        daily_status.to_csv(report_dir / "daily_status.csv", index=False)
        return str(report_dir), exc

def initialize_attendance_file():
    if not os.path.exists(ATTENDANCE_FILE):
        with open(ATTENDANCE_FILE, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(["date", "emp_id", "name", "in_time", "out_time", "status"])

def log_attendance(date, emp_id, name, in_time=None, out_time=None, status=""):
    # Update existing record or append new
    rows = []
    found = False
    if os.path.exists(ATTENDANCE_FILE):
        with open(ATTENDANCE_FILE, 'r', newline='') as f:
            reader = csv.reader(f)
            header = next(reader)
            rows.append(header)
            for row in reader:
                if row[0] == date and row[1] == emp_id:
                    if in_time:
                        row[3] = in_time
                    if out_time:
                        row[4] = out_time
                    if status:
                        row[5] = status
                    found = True
                rows.append(row)
    if not found:
        rows.append([date, emp_id, name, in_time if in_time else "", out_time if out_time else "", status])
    with open(ATTENDANCE_FILE, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerows(rows)

def get_today_attendance(emp_id):
    date_today = datetime.now().strftime("%Y-%m-%d")
    if os.path.exists(ATTENDANCE_FILE):
        with open(ATTENDANCE_FILE, 'r', newline='') as f:
            reader = csv.reader(f)
            next(reader)  # skip header
            for row in reader:
                if row[0] == date_today and row[1] == emp_id:
                    return row
    return None

# ================== GUI APPLICATION ==================
class AttendanceApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Face Recognition Attendance System")
        self.root.geometry("800x600")
        self.config = load_config()
        self.admin_logged_in = False

        self.content = Frame(root)
        self.content.pack(expand=True, fill=BOTH, padx=20, pady=20)

        # Cap
        self.cap = cv2.VideoCapture(0)
        self.show_video = False
        self.video_thread = None
        self.show_home()

    def clear_content(self):
        for widget in self.content.winfo_children():
            widget.destroy()

    def show_home(self):
        self.clear_content()
        Label(self.content, text="Face Recognition Attendance System", font=("Helvetica", 18, "bold")).pack(pady=20)
        Label(self.content, text="Choose user type", font=("Helvetica", 12)).pack(pady=10)
        Button(self.content, text="Administrator", width=30, command=self.show_admin_login).pack(pady=8)
        Button(self.content, text="Employees", width=30, command=self.show_employee_panel).pack(pady=8)
        Button(self.content, text="Exit", width=30, command=self.root.quit).pack(pady=20)

    def show_admin_login(self):
        password = simpledialog.askstring("Administrator Login", "Enter administrator password:", show="*")
        if password is None:
            return
        if password != self.config["admin_password"]:
            messagebox.showerror("Access Denied", "Incorrect administrator password.")
            return
        self.admin_logged_in = True
        self.show_admin_panel()

    def require_admin_key(self):
        key = simpledialog.askstring("Security Key", "Enter management security key:", show="*")
        if key is None:
            return False
        if key != self.config["management_key"]:
            messagebox.showerror("Access Denied", "Incorrect management security key.")
            return False
        return True

    def show_admin_panel(self):
        self.clear_content()
        Label(self.content, text="Administrator Panel", font=("Helvetica", 18, "bold")).pack(pady=12)
        self.office_label = Label(
            self.content,
            text="Office Time: {} - {}".format(self.config['start'], self.config['end']),
            font=("Helvetica", 12),
        )
        self.office_label.pack(pady=8)

        buttons_frame = Frame(self.content)
        buttons_frame.pack(pady=10)
        Button(buttons_frame, text="Set Office Time", width=28, command=self.set_office_time).grid(row=0, column=0, pady=5, padx=10)
        Button(buttons_frame, text="Register New Employee", width=28, command=self.register_employee).grid(row=0, column=1, pady=5, padx=10)
        Button(buttons_frame, text="View Employees List", width=28, command=self.show_employees_list).grid(row=1, column=0, pady=5, padx=10)
        Button(buttons_frame, text="Update Employee Details", width=28, command=self.update_employee_details).grid(row=1, column=1, pady=5, padx=10)
        Button(buttons_frame, text="Delete Employee", width=28, command=self.delete_employee).grid(row=2, column=0, pady=5, padx=10)
        Button(buttons_frame, text="Generate Monthly Report", width=28, command=self.generate_report).grid(row=2, column=1, pady=5, padx=10)
        Button(buttons_frame, text="Change Password / Key", width=28, command=self.change_admin_security).grid(row=3, column=0, pady=5, padx=10)
        Button(buttons_frame, text="Back", width=28, command=self.show_home).grid(row=4, column=0, pady=15, padx=10)
        Button(buttons_frame, text="Exit", width=28, command=self.root.quit).grid(row=4, column=1, pady=15, padx=10)

    def show_employee_panel(self):
        self.clear_content()
        Label(self.content, text="Employees Panel", font=("Helvetica", 18, "bold")).pack(pady=20)
        Label(
            self.content,
            text="Office Time: {} - {}".format(self.config['start'], self.config['end']),
            font=("Helvetica", 12),
        ).pack(pady=8)
        Button(self.content, text="Punch In", width=30, command=self.punch_in).pack(pady=8)
        Button(self.content, text="Punch Out", width=30, command=self.punch_out).pack(pady=8)
        Button(self.content, text="Back", width=30, command=self.show_home).pack(pady=20)

    def set_office_time(self):
        start = simpledialog.askstring("Office Start Time", "Enter start time (HH:MM):", initialvalue=self.config['start'])
        if start:
            end = simpledialog.askstring("Office End Time", "Enter end time (HH:MM):", initialvalue=self.config['end'])
            if end:
                try:
                    datetime.strptime(start, "%H:%M")
                    datetime.strptime(end, "%H:%M")
                except ValueError:
                    messagebox.showerror("Invalid Time", "Please enter time in HH:MM format.")
                    return
                self.config["start"] = start
                self.config["end"] = end
                save_config(self.config)
                messagebox.showinfo("Success", "Office time updated!")
                if hasattr(self, "office_label"):
                    self.office_label.config(text="Office Time: {} - {}".format(self.config['start'], self.config['end']))

    def register_employee(self):
        if not self.require_admin_key():
            return
        name = simpledialog.askstring("Employee Name", "Enter employee name:")
        if not name:
            return
        emp_id = simpledialog.askstring("Employee ID", "Enter employee ID:")
        if not emp_id:
            return
        if employee_exists(emp_id):
            messagebox.showerror("Duplicate ID", f"Employee ID {emp_id} already exists.")
            return

        # Start capturing face
        messagebox.showinfo("Register", "Look at the camera. Press 'SPACE' to capture. Press 'ESC' when done.")
        encodings, names = load_encodings()
        temp_encodings = []

        cap = cv2.VideoCapture(0)
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            cv2.imshow("Register Employee", frame)
            key = cv2.waitKey(1) & 0xFF
            if key == ord(' '):  # Space to capture
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                boxes = face_recognition.face_locations(rgb)
                if len(boxes) == 1:
                    encoding = face_recognition.face_encodings(rgb, boxes)[0]
                    temp_encodings.append(encoding)
                    messagebox.showinfo("Capture", "Face captured! Press SPACE again or ESC to finish.")
                else:
                    messagebox.showwarning("Warning", "Make sure only one face is visible.")
            elif key == 27:  # ESC
                break
        cap.release()
        cv2.destroyAllWindows()

        if temp_encodings:
            avg_encoding = np.mean(temp_encodings, axis=0)
            encodings.append(avg_encoding)
            names.append(emp_id + ":" + name)  # store as "ID:Name"
            save_encodings(encodings, names)
            messagebox.showinfo("Success", f"Employee {name} registered with ID {emp_id}.")
        else:
            messagebox.showerror("Error", "No face captured.")

    def show_employees_list(self):
        if not self.require_admin_key():
            return

        employees = get_registered_employees()
        if not employees:
            messagebox.showinfo("Employees List", "No employees registered.")
            return

        list_window = Toplevel(self.root)
        list_window.title("Employees List")
        list_window.geometry("500x400")

        Label(list_window, text="Registered Employees", font=("Helvetica", 14, "bold")).pack(pady=10)

        table_frame = Frame(list_window)
        table_frame.pack(expand=True, fill=BOTH, padx=15, pady=10)

        columns = ("id", "name")
        tree = ttk.Treeview(table_frame, columns=columns, show="headings")
        tree.heading("id", text="Employee ID")
        tree.heading("name", text="Employee Name")
        tree.column("id", width=140, anchor=CENTER)
        tree.column("name", width=280, anchor=W)

        scrollbar = ttk.Scrollbar(table_frame, orient=VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(side=LEFT, expand=True, fill=BOTH)
        scrollbar.pack(side=RIGHT, fill=Y)

        for employee in employees:
            tree.insert("", END, values=(employee["id"], employee["name"]))

        Button(list_window, text="Close", width=20, command=list_window.destroy).pack(pady=10)

    def update_employee_details(self):
        if not self.require_admin_key():
            return
        encodings, names = load_encodings()
        if not names:
            messagebox.showerror("Error", "No employees registered.")
            return

        emp_id = simpledialog.askstring("Update Employee", "Enter current employee ID:")
        if not emp_id:
            return

        match_index = None
        current_name = ""
        for index, employee in enumerate(names):
            if ":" in employee:
                stored_id, stored_name = parse_employee(employee)
                if stored_id == emp_id:
                    match_index = index
                    current_name = stored_name
                    break

        if match_index is None:
            messagebox.showerror("Not Found", f"No employee found with ID {emp_id}.")
            return

        new_id = simpledialog.askstring("Update Employee", "Enter new employee ID:", initialvalue=emp_id)
        if not new_id:
            return
        if new_id != emp_id and employee_exists(new_id):
            messagebox.showerror("Duplicate ID", f"Employee ID {new_id} already exists.")
            return
        new_name = simpledialog.askstring("Update Employee", "Enter new employee name:", initialvalue=current_name)
        if not new_name:
            return

        names[match_index] = f"{new_id}:{new_name}"
        save_encodings(encodings, names)
        self.update_attendance_employee(emp_id, new_id, new_name)
        messagebox.showinfo("Success", "Employee details updated.")

    def delete_employee(self):
        if not self.require_admin_key():
            return
        encodings, names = load_encodings()
        if not names:
            messagebox.showerror("Error", "No employees registered.")
            return

        emp_id = simpledialog.askstring("Delete Employee", "Enter employee ID to delete:")
        if not emp_id:
            return

        match_index = None
        emp_name = ""
        for index, employee in enumerate(names):
            if ":" in employee:
                stored_id, stored_name = parse_employee(employee)
                if stored_id == emp_id:
                    match_index = index
                    emp_name = stored_name
                    break

        if match_index is None:
            messagebox.showerror("Not Found", f"No employee found with ID {emp_id}.")
            return

        confirm = messagebox.askyesno("Confirm Delete", f"Delete {emp_name} ({emp_id})?")
        if not confirm:
            return

        encodings.pop(match_index)
        names.pop(match_index)
        save_encodings(encodings, names)
        messagebox.showinfo("Deleted", f"{emp_name} deleted from registered employees.")

    def update_attendance_employee(self, old_id, new_id, new_name):
        if not os.path.exists(ATTENDANCE_FILE):
            return
        rows = []
        with open(ATTENDANCE_FILE, 'r', newline='') as f:
            reader = csv.reader(f)
            for row in reader:
                if len(row) >= 3 and row[1] == old_id:
                    row[1] = new_id
                    row[2] = new_name
                rows.append(row)
        with open(ATTENDANCE_FILE, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerows(rows)

    def change_admin_security(self):
        if not self.require_admin_key():
            return
        new_password = simpledialog.askstring("Admin Password", "Enter new administrator password:", show="*")
        if not new_password:
            return
        new_key = simpledialog.askstring("Management Key", "Enter new management security key:", show="*")
        if not new_key:
            return
        self.config["admin_password"] = new_password
        self.config["management_key"] = new_key
        save_config(self.config)
        messagebox.showinfo("Success", "Administrator password and management key updated.")

    def punch_in(self):
        self.perform_attendance("in")

    def punch_out(self):
        self.perform_attendance("out")

    def perform_attendance(self, action):
        encodings, names = load_encodings()
        if not encodings:
            messagebox.showerror("Error", "No employees registered. Please register first.")
            return

        date_today = datetime.now().strftime("%Y-%m-%d")
        now = datetime.now()
        current_time = now.strftime("%H:%M:%S")

        # Open webcam
        cap = cv2.VideoCapture(0)
        matched_emp = None
        start_time = datetime.now()

        while (datetime.now() - start_time).seconds < 10:  # 10 second timeout
            ret, frame = cap.read()
            if not ret:
                break
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            boxes = face_recognition.face_locations(rgb)
            if boxes:
                face_encodings = face_recognition.face_encodings(rgb, boxes)
                for face_encoding in face_encodings:
                    matches = face_recognition.compare_faces(encodings, face_encoding, tolerance=0.5)
                    if True in matches:
                        idx = matches.index(True)
                        matched_emp = names[idx]  # format "ID:Name"
                        break
                if matched_emp:
                    break
            cv2.imshow("Punch " + action.capitalize(), frame)
            if cv2.waitKey(1) & 0xFF == 27:
                break
        cap.release()
        cv2.destroyAllWindows()

        if not matched_emp:
            messagebox.showerror("Error", "No registered face detected.")
            return

        emp_id, emp_name = matched_emp.split(":", 1)
        record = get_today_attendance(emp_id)

        if action == "in":
            if record and record[3]:  # in_time already exists
                messagebox.showwarning("Warning", f"{emp_name} already punched IN today at {record[3]}.")
                return
            # Check if within office start time (grace period of 15 mins)
            office_start = datetime.strptime(self.config['start'], "%H:%M").time()
            grace_end = (datetime.combine(now.date(), office_start) + timedelta(minutes=15)).time()
            status = "Present"
            if now.time() > grace_end:
                status = "Late"
            log_attendance(date_today, emp_id, emp_name, in_time=current_time, status=status)
            messagebox.showinfo("Punch In", f"{emp_name} punched IN at {current_time} [{status}]")
        else:  # out
            if not record:
                messagebox.showwarning("Warning", f"{emp_name} has not punched IN today.")
                return
            if record[4]:  # out_time already exists
                messagebox.showwarning("Warning", f"{emp_name} already punched OUT today at {record[4]}.")
                return
            office_end = datetime.strptime(self.config['end'], "%H:%M").time()
            office_end_dt = datetime.combine(now.date(), office_end)
            if now < office_end_dt:
                remaining = format_remaining_time(office_end_dt - now)
                messagebox.showwarning(
                    "Punch Out Not Allowed",
                    f"You cannot punch OUT before office end time ({self.config['end']}).\n"
                    f"Remaining time: {remaining}",
                )
                return

            status = record[5] if record[5] else "Present"
            log_attendance(date_today, emp_id, emp_name, out_time=current_time, status=status)
            messagebox.showinfo("Punch Out", f"{emp_name} punched OUT at {current_time} [{status}]")

    def generate_report(self):
        if not self.require_admin_key():
            return

        # Ask for month in YYYY-MM format
        month = simpledialog.askstring("Monthly Report", "Enter month (YYYY-MM):", initialvalue=datetime.now().strftime("%Y-%m"))
        if not month:
            return
        try:
            month_start = datetime.strptime(month, "%Y-%m")
        except ValueError:
            messagebox.showerror("Invalid Month", "Please enter month in YYYY-MM format.")
            return

        employees = get_registered_employees()
        if not employees:
            messagebox.showerror("Error", "No employees registered.")
            return

        if os.path.exists(ATTENDANCE_FILE):
            df = pd.read_csv(ATTENDANCE_FILE, dtype=str).fillna("")
        else:
            df = pd.DataFrame(columns=["date", "emp_id", "name", "in_time", "out_time", "status"])

        if not df.empty:
            df['date'] = pd.to_datetime(df['date'], errors='coerce')
            month_df = df.loc[df['date'].dt.strftime('%Y-%m') == month].copy()
            month_df['date'] = month_df['date'].dt.strftime('%Y-%m-%d')
        else:
            month_df = df.copy()

        days_in_month = calendar.monthrange(month_start.year, month_start.month)[1]
        today = datetime.now()
        if month_start.year == today.year and month_start.month == today.month:
            report_days = today.day
        else:
            report_days = days_in_month
        date_columns = [
            f"{month_start.year}-{month_start.month:02d}-{day:02d}"
            for day in range(1, report_days + 1)
        ]

        summary_rows = []
        daily_rows = []
        for employee in employees:
            emp_id = employee["id"]
            emp_name = employee["name"]
            emp_records = month_df.loc[month_df["emp_id"] == emp_id].copy()
            present_days = len(emp_records.loc[emp_records["in_time"] != ""])
            absent_days = max(0, report_days - present_days)
            summary_rows.append({
                "emp_id": emp_id,
                "name": emp_name,
                "present_days": present_days,
                "absent_days": absent_days,
                "first_punch_in": emp_records["in_time"].iloc[0] if not emp_records.empty else "",
                "last_punch_out": emp_records["out_time"].iloc[-1] if not emp_records.empty else "",
            })

            status_by_date = dict(zip(emp_records["date"], emp_records["status"]))
            daily_row = {"emp_id": emp_id, "name": emp_name}
            for report_date in date_columns:
                daily_row[report_date] = status_by_date.get(report_date, "Absent")
            daily_rows.append(daily_row)

        employee_summary = pd.DataFrame(summary_rows)
        daily_status = pd.DataFrame(daily_rows)
        detailed_columns = ["date", "emp_id", "name", "in_time", "out_time", "status"]
        detailed = month_df.reindex(columns=detailed_columns)

        report_path, excel_error = save_monthly_report(month, employee_summary, detailed, daily_status)
        if excel_error:
            messagebox.showwarning(
                "Report Saved as CSV",
                "Excel report could not be generated because the Excel writer package is missing.\n\n"
                f"CSV report files were saved in: {report_path}\n\n"
                "To generate .xlsx files, install openpyxl:\n"
                "pip install openpyxl",
            )
        else:
            messagebox.showinfo("Report", f"Report saved as {report_path}")

    def on_closing(self):
        if self.cap.isOpened():
            self.cap.release()
        self.root.destroy()

if __name__ == "__main__":
    initialize_attendance_file()
    root = Tk()
    app = AttendanceApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    root.mainloop()
