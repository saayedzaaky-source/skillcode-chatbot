@echo off
echo ==========================================
echo   SkillCode GPT Deployment Preparer
echo ==========================================
echo.
echo [1/3] Initializing Git repository...
git init
git add .
git commit -m "Prepare for one-click Render deployment with PostgreSQL"
git branch -M main

echo.
echo [2/3] Repository is ready!
echo.
echo To finish publishing online:
echo 1. Go to https://github.com/new
echo 2. Name your repo "skillcode-chatbot" and click "Create"
echo 3. Copy the URL of your new repo (e.g., https://github.com/yourname/skillcode-chatbot.git)
echo 4. Run the following command in this terminal:
echo    git remote add origin YOUR_REPO_URL
echo    git push -u origin main
echo.
echo [3/3] After pushing, go to Render.com:
echo 1. Click "New +" then "Blueprint"
echo 2. Connect your GitHub repository
echo 3. Render will automatically create the App AND the Database!
echo.
echo ==========================================
pause
