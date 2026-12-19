"""One bounded external CPU load for the PERF-02 self-test."""
from time import perf_counter


if __name__ == "__main__":
    stop = perf_counter()+1.5
    while perf_counter() < stop:
        pass
