module lat(input a, output reg y);
  always @* if (!a) y = 1'b1;
endmodule
