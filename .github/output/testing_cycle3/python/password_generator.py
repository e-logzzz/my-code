import random
import string


def generate_password():
    while True:
        try:
            length = int(input("Enter password length: "))
            if length <= 0:
                print("Length must be positive. Try again.")
                continue
            break
        except ValueError:
            print("Invalid input. Please enter a number.")

    while True:
        special = input("Include special characters? (yes/no): ").lower()
        if special in ["yes", "no"]:
            break
        print("Invalid input. Please enter 'yes' or 'no'.")

    chars = string.ascii_letters + string.digits
    if special == "yes":
        chars += string.punctuation

    password = "".join(random.choices(chars, k=length))
    print(f"Generated password: {password}")


if __name__ == "__main__":
    generate_password()
