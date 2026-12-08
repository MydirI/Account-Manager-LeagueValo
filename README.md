# Riot Account Manager

This application allows you to manage your Riot Games accounts and quickly launch games.

## Features

- Add multiple Riot accounts
- Browse your accounts in an animated, looping carousel
- View account information (summoner icon, Riot ID and solo-queue rank) from OP.GG
- Launch League of Legends or Valorant with the selected account

## Screenshot

<img width="792" height="514" alt="{55F8669F-5C6A-419F-B593-5FEA0AD10BB5}" src="https://github.com/user-attachments/assets/6ef0a700-934b-4d86-96d0-048dde578720" />


## Installation

1. Make sure you have Python installed (version 3.8 or higher) on Windows
2. Install the required packages using pip:

   ```bash
   pip install customtkinter CTkToolTip opgg.py requests pillow cachetools psutil pyautogui pygetwindow pyperclip pywinstyles pywin32 opencv-python
   ```

3. Clone or download this project to your computer.

4. To change background, replace `assets/background.jpg` (800x500)

5. Run the application:

   ```bash
   python main.py
   ```

## Usage

### Adding an account

1. Click the "+" button to add a new account.
2. Fill in the fields in this order:
   1. **pseudo#id**: your Riot ID (e.g., "YourName#Tagline")
   2. **username**: your Riot login username
   3. **password**: your Riot login password
3. Click the arrow button to save.

### Browsing accounts

Accounts are shown in a carousel: the selected account is in the center, with its Riot ID and rank underneath.
Its neighbours are shown smaller on each side. The carousel loops around after the last account.

- Click the **‹ / ›** arrows, use the **mouse wheel**, or press the **← / →** keys to scroll.
- Click an account on the side to bring it to the center.

### Launching a game

1. Select the game you want to play from the dropdown menu (League of Legends or Valorant).
2. Bring the account you want to the center of the carousel.
3. Click it (or press **Enter**). The game will launch with that account.

### Managing accounts

- Right-click on an account to delete or modify it.

## Notes

- The application uses OP.GG (through the `opgg.py` library) to fetch summoner icons and ranks. Results are cached for 3 hours in `data/cache.json` and icons are saved in `assets/summoner_icon/`. If OP.GG is down or the API changes, the images and ranks may not update.
- Accounts are searched in the EUW region.
- Your passwords are stored in plain text in `data/profiles_data.json`. Please ensure the security of your computer.

## Troubleshooting

If you encounter issues:

- Make sure the `data` directory exists and is writable.
- If images and ranks are not loading, check your internet connection and OP.GG's status. Make sure your Riot ID is entered exactly as `Name#Tag` (with the tag, and without invisible characters copied from the Riot client).
- If the game doesn't launch, check that the game is installed and the path is correct.

## Disclaimer

This project is not affiliated with Riot Games. Use at your own risk.

