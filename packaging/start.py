import multiprocessing

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from characteranimator.programs.packaged import main

    main()
