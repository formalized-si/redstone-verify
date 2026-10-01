// z shares the `output` keyword with y; the old port parser dropped it
module two(input a, output y, z);
  assign y = ~a;
  assign z = a;
endmodule
