import sys
import random
import psycopg2
from passlib.hash import bcrypt as passlib_bcrypt
from PIL import Image, ImageTk
import tkinter as tk
from tkinter import messagebox

DB_CONFIG = {
    "dbname": "system",
    "user": "postgres",
    "password": "1234",
    "host": "localhost",
    "port": "5432"
}

def execute_query(query, params=(), fetchone=False, fetchall=False, commit=False):
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()
    try:
        cur.execute(query, params)
        if commit:
            conn.commit()
        if fetchone:
            return cur.fetchone()
        if fetchall:
            return cur.fetchall()
    finally:
        cur.close()
        conn.close()

def hash_password(password):
    return passlib_bcrypt.hash(password)

def check_password(password, hashed):
    try:
        return passlib_bcrypt.verify(password, hashed)
    except Exception:
        return False

class PuzzleCaptcha:
    def __init__(self, parent, on_success, user_id=None):
        self.parent = parent
        self.on_success = on_success
        self.user_id = user_id
        self.attempts = 0

        self.window = tk.Toplevel(parent)
        self.window.title("Капча")
        self.window.geometry("600x750")
        self.window.resizable(False, False)
        self.window.grab_set()

        tk.Label(self.window, text="Соберите фото", font=("Arial", 12, "bold")).pack(pady=15)

        self.canvas = tk.Canvas(self.window, width=540, height=540, bg="#ccc", highlightthickness=2)
        self.canvas.pack(pady=5)

        self.load_and_split_image()

        btn_frame = tk.Frame(self.window)
        btn_frame.pack(pady=20)

        tk.Button(btn_frame, text="Перемешать", command=self.shuffle_pieces, width=15).pack(side="left", padx=10)
        tk.Button(btn_frame, text="Проверить", command=self.check_puzzle, width=15).pack(side="left", padx=10)

        self.force_shuffle()

    def load_and_split_image(self):
        self.original = Image.open("cap.jpg").convert("RGB").resize((540, 540), Image.Resampling.LANCZOS)
        self.piece_size = 270
        self.pieces = []

        for i in range(4):
            row, col = divmod(i, 2)
            piece = self.original.crop((col * 270, row * 270, (col + 1) * 270, (row + 1) * 270))
            self.pieces.append(ImageTk.PhotoImage(piece))

    def draw_current_state(self):
        self.canvas.delete("all")
        for i, piece_idx in enumerate(self.current_order):
            row, col = divmod(i, 2)
            x = col * 270 + 135
            y = row * 270 + 135
            self.canvas.create_image(x, y, image=self.pieces[piece_idx])

    def force_shuffle(self):
        self.current_order = list(range(4))
        while self.current_order == list(range(4)):
            random.shuffle(self.current_order)
        self.draw_current_state()

    def shuffle_pieces(self):
        if random.random() < 0.35:
            self.current_order = list(range(4))
        else:
            self.current_order = list(range(4))
            random.shuffle(self.current_order)
        self.draw_current_state()

    def block_user_in_db(self):
        if self.user_id:
            try:
                execute_query("UPDATE users SET is_blocked = TRUE WHERE user_id = %s", (self.user_id,), commit=True)
            except Exception as e:
                print(f"Ошибка при блокировке: {e}")

    def check_puzzle(self):
        if self.current_order == list(range(4)):
            self.window.destroy()
            self.on_success()
        else:
            self.attempts += 1
            remaining = 3 - self.attempts
            if remaining <= 0:
                self.block_user_in_db()
                messagebox.showerror("Блокировка", "Вы трижды ошиблись. Аккаунт заблокирован.")
                self.window.destroy()
            else:
                messagebox.showwarning("Неверно", f"Картинка не собрана.\nОсталось попыток проверки: {remaining}")
                self.force_shuffle()

class LoginWindow:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Авторизация")
        self.root.geometry("400x340")
        self.root.resizable(False, False)

        self.login_var = tk.StringVar()
        self.pass_var = tk.StringVar()

        tk.Label(self.root, text="Вход в систему", font=("Arial", 16, "bold")).pack(pady=20)
        tk.Label(self.root, text="Логин:").pack(anchor="w", padx=50)
        tk.Entry(self.root, textvariable=self.login_var, width=30).pack(pady=5)
        tk.Label(self.root, text="Пароль:").pack(anchor="w", padx=50)
        tk.Entry(self.root, textvariable=self.pass_var, show="*", width=30).pack(pady=5)

        tk.Button(self.root, text="Войти", command=self.attempt_login, bg="#4CAF50", fg="white", font=("Arial", 10), width=16).pack(pady=25)
        self.root.mainloop()

    def attempt_login(self):
        login = self.login_var.get().strip()
        password = self.pass_var.get().strip()

        if not login or not password:
            messagebox.showwarning("Ошибка", "Введите логин и пароль")
            return

        try:
            user = execute_query("""
                SELECT user_id, password_hash, role, is_blocked, failed_attempts 
                FROM users WHERE login = %s
            """, (login,), fetchone=True)

            if not user:
                messagebox.showerror("Ошибка", "Неверный логин или пароль.")
                return

            user_id, password_hash, role, is_blocked, failed_attempts = user

            if is_blocked:
                messagebox.showerror("Блокировка", "Ваш аккаунт заблокирован. Обратитесь к администратору.")
                return

            if not check_password(password, password_hash):
                new_att = failed_attempts + 1
                blocked = new_att >= 3
                execute_query("UPDATE users SET failed_attempts=%s, is_blocked=%s WHERE user_id=%s", (new_att, blocked, user_id), commit=True)
                if blocked:
                    messagebox.showerror("Блокировка", "Вы заблокированы за перебор пароля.")
                else:
                    messagebox.showerror("Ошибка", f"Неверный пароль. Попыток: {new_att}/3")
                return

            execute_query("UPDATE users SET failed_attempts = 0 WHERE user_id = %s", (user_id,), commit=True)

            if role == "Администратор":
                messagebox.showinfo("Успех", "Добро пожаловать, Администратор")
                self.root.destroy()
                AdminPanel()
            else:
                PuzzleCaptcha(self.root, self.finalize_login, user_id=user_id)
        except Exception as e:
            messagebox.showerror("Ошибка БД", f"Нет связи с базой:\n{str(e)}")

    def finalize_login(self):
        self.root.destroy()
        messagebox.showinfo("Система", "Доступ разрешен. Добро пожаловать!")

class AdminPanel:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Панель администратора")
        self.root.geometry("620x480")

        tk.Label(self.root, text="Панель администратора", font=("Arial", 14, "bold")).pack(pady=15)
        tk.Button(self.root, text="Добавить нового пользователя", command=lambda: AddUserWindow(), width=35, bg="#2196F3", fg="white").pack(pady=8)
        tk.Button(self.root, text="Список пользователей (редактирование)", command=lambda: UsersListWindow(), width=35, bg="#2196F3", fg="white").pack(pady=8)
        tk.Button(self.root, text="Выход", command=self.root.destroy, bg="red", fg="white", width=20).pack(pady=30)
        self.root.mainloop()

class AddUserWindow:
    def __init__(self):
        self.win = tk.Toplevel()
        self.win.title("Новый пользователь")
        self.win.geometry("400x280")

        self.login_var = tk.StringVar()
        self.pass_var = tk.StringVar()
        self.role_var = tk.StringVar(value="Пользователь")

        tk.Label(self.win, text="Добавление пользователя", font=("Arial", 12)).pack(pady=10)
        tk.Label(self.win, text="Логин:").pack(anchor="w", padx=40)
        tk.Entry(self.win, textvariable=self.login_var).pack(pady=5)
        tk.Label(self.win, text="Пароль:").pack(anchor="w", padx=40)
        tk.Entry(self.win, textvariable=self.pass_var, show="*").pack(pady=5)
        tk.Label(self.win, text="Роль:").pack(anchor="w", padx=40)
        tk.Radiobutton(self.win, text="Пользователь", variable=self.role_var, value="Пользователь").pack()
        tk.Radiobutton(self.win, text="Администратор", variable=self.role_var, value="Администратор").pack()

        tk.Button(self.win, text="Добавить", command=self.save, bg="green", fg="white").pack(pady=15)

    def save(self):
        login = self.login_var.get().strip()
        password = self.pass_var.get().strip()
        role = self.role_var.get()

        if not login or not password:
            messagebox.showwarning("Ошибка", "Логин и пароль обязательны")
            return

        password_hash = hash_password(password)
        try:
            execute_query("""
                INSERT INTO users (login, password_hash, role, is_blocked, failed_attempts) 
                VALUES (%s, %s, %s, FALSE, 0)
            """, (login, password_hash, role), commit=True)
            messagebox.showinfo("Готово", f"Пользователь {login} добавлен")
            self.win.destroy()
        except psycopg2.IntegrityError:
            messagebox.showerror("Ошибка", "Пользователь с таким логином уже существует")
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

class UsersListWindow:
    def __init__(self):
        self.win = tk.Toplevel()
        self.win.title("Список пользователей")
        self.win.geometry("800x550")

        tk.Label(self.win, text="Список пользователей (двойной клик для редактирования)", font=("Arial", 12)).pack(pady=10)
        self.listbox = tk.Listbox(self.win, width=90, height=22)
        self.listbox.pack(pady=10, padx=20)
        self.listbox.bind("<Double-Button-1>", self.edit_user)

        btn_frame = tk.Frame(self.win)
        btn_frame.pack(pady=10)
        tk.Button(btn_frame, text="Разблокировать", command=self.unblock, bg="orange").pack(side="left", padx=8)
        tk.Button(btn_frame, text="Обновить список", command=self.load).pack(side="left", padx=8)
        self.load()

    def load(self):
        self.listbox.delete(0, tk.END)
        try:
            users = execute_query("SELECT user_id, login, role, is_blocked FROM users ORDER BY user_id", fetchall=True)
            for r in users:
                status = "ЗАБЛОКИРОВАН" if r[3] else "активен"
                self.listbox.insert(tk.END, f"ID:{r[0]} | Логин: {r[1]} | Роль: {r[2]} | [{status}]")
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    def edit_user(self, event):
        sel = self.listbox.curselection()
        if not sel: return
        text = self.listbox.get(sel[0])
        user_id = int(text.split("ID:")[1].split()[0])
        EditUserWindow(user_id, self.load)

    def unblock(self):
        sel = self.listbox.curselection()
        if not sel:
            messagebox.showwarning("Внимание", "Выберите пользователя")
            return
        text = self.listbox.get(sel[0])
        uid = int(text.split("ID:")[1].split()[0])

        try:
            execute_query("UPDATE users SET is_blocked=FALSE, failed_attempts=0 WHERE user_id=%s", (uid,), commit=True)
            messagebox.showinfo("Успех", "Пользователь разблокирован")
            self.load()
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

class EditUserWindow:
    def __init__(self, user_id, refresh_callback):
        self.user_id = user_id
        self.refresh_callback = refresh_callback
        self.win = tk.Toplevel()
        self.win.title("Редактирование пользователя")
        self.win.geometry("420x320")

        self.login_var = tk.StringVar()
        self.pass_var = tk.StringVar()
        self.role_var = tk.StringVar()

        self.load_user_data()

        tk.Label(self.win, text="Редактирование пользователя", font=("Arial", 12, "bold")).pack(pady=10)
        tk.Label(self.win, text="Логин:").pack(anchor="w", padx=40)
        tk.Entry(self.win, textvariable=self.login_var).pack(pady=5)
        tk.Label(self.win, text="Новый пароль (оставьте пустым, если не меняете):").pack(anchor="w", padx=40)
        tk.Entry(self.win, textvariable=self.pass_var, show="*").pack(pady=5)
        tk.Label(self.win, text="Роль:").pack(anchor="w", padx=40)
        tk.Radiobutton(self.win, text="Пользователь", variable=self.role_var, value="Пользователь").pack()
        tk.Radiobutton(self.win, text="Администратор", variable=self.role_var, value="Администратор").pack()

        btn_frame = tk.Frame(self.win)
        btn_frame.pack(pady=20)
        tk.Button(btn_frame, text="Сохранить", command=self.save, bg="green", fg="white").pack(side="left", padx=10)
        tk.Button(btn_frame, text="Отмена", command=self.win.destroy).pack(side="left", padx=10)

    def load_user_data(self):
        row = execute_query("SELECT login, role FROM users WHERE user_id = %s", (self.user_id,), fetchone=True)
        if row:
            self.login_var.set(row[0])
            self.role_var.set(row[1])

    def save(self):
        new_login = self.login_var.get().strip()
        new_password = self.pass_var.get().strip()
        new_role = self.role_var.get()

        if not new_login or not new_role:
            messagebox.showwarning("Ошибка", "Логин и роль обязательны")
            return

        try:
            if new_password:
                password_hash = hash_password(new_password)
                execute_query("""
                    UPDATE users 
                    SET login = %s, password_hash = %s, role = %s 
                    WHERE user_id = %s
                """, (new_login, password_hash, new_role, self.user_id), commit=True)
            else:
                execute_query("""
                    UPDATE users 
                    SET login = %s, role = %s 
                    WHERE user_id = %s
                """, (new_login, new_role, self.user_id), commit=True)

            messagebox.showinfo("Успех", "Данные пользователя обновлены")
            self.win.destroy()
            self.refresh_callback()
        except psycopg2.IntegrityError:
            messagebox.showerror("Ошибка", "Логин уже занят другим пользователем")
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

if __name__ == "__main__":
    LoginWindow()