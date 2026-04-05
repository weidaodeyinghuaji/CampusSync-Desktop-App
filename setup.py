from setuptools import find_packages, setup


setup(
    name="campussync-desktop",
    version="1.0.0",
    description="CampusSync Schedule Manager Desktop",
    python_requires=">=3.10",
    packages=find_packages(),
    include_package_data=True,
    install_requires=[
        "PySide6>=6.8.0",
        "icalendar>=6.1.0",
        "Pillow>=11.0.0",
        "opencv-python>=4.10.0.84",
        "pytesseract>=0.3.13",
        "python-dateutil>=2.9.0",
        "plyer>=2.1.0",
    ],
    extras_require={"encryption": ["pysqlcipher3>=1.2.0"]},
    entry_points={"console_scripts": ["campussync=campussync_desktop.app:main"]},
)
